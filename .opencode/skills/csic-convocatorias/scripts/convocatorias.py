#!/usr/bin/env python3
"""Seguimiento de convocatorias de personal del CSIC.

El script hace solo lo determinista: recoger el listado de la sede electronica,
hidratar una ficha por convocatoria (con extracto de los PDF oficiales),
deduplicar y calcular senales heurísticas. El juicio final (si el destino es
Valencia y si el grupo profesional encaja) lo escribe el agente en el indice.

Cada convocatoria se guarda UNA vez en `convocatorias/csic/fichas/<id>.md`: en
las siguientes ejecuciones no se vuelve a pedir salvo `--refrescar`.
"""

from __future__ import annotations

import argparse
import html as htmllib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = SKILL_DIR.parent.parent.parent

# Directorio de datos, separado de ofertas/ (ofertas de empresas).
# La variable de entorno solo existe para poder probar sin tocar datos reales.
DATA_DIR = Path(
    os.environ.get("CSIC_CONVOCATORIAS_DIR") or (PROJECT_ROOT / "convocatorias")
)
CSIC_DIR = DATA_DIR / "csic"
FICHAS_DIR = CSIC_DIR / "fichas"
PDFS_DIR = CSIC_DIR / "pdfs"
INDEX_PATH = CSIC_DIR / "index.json"
CENTROS_PATH = Path(__file__).resolve().parent / "centros-valencia.txt"

# Reutiliza el unico modulo del repositorio que conoce Telegram (spec 09).
NOTIFICADOR = (
    PROJECT_ROOT / ".opencode" / "skills" / "auto-apply" / "scripts" / "notificar_telegram.py"
)

BASE_URL = "https://sede.csic.gob.es"
LISTADO_URL = f"{BASE_URL}/convocatorias"
DETALLE_URL = f"{BASE_URL}/tramites/convocatorias-de-personal/convocatoria/{{id}}"
REDIRECT_URL = f"{BASE_URL}/tramites/convocatorias-de-personal/convocatoria/url-externa"

USER_AGENT = "csic-convocatorias/1.0 (uso personal; 1 peticion/s; OpenCode)"
REQUEST_TIMEOUT = 30
MIN_INTERVALO = 1.0
DEFAULT_DIAS = 30
MAX_PAGINAS = 50
MAX_PAGINAS_PDF = 40
MAX_PDFS = 2
MAX_FRAGMENTOS = 30

TMP_DIR = Path("/tmp/opencode") if Path("/tmp/opencode").is_dir() else Path(tempfile.gettempdir())

ESTADOS = {
    "abierta": "83",
    "vacantes": "2",
    "tramitacion": "3",
    "inicial": "1",
    "finalizado": "4",
    "oposicion": "136",
}

SUBTIPOS = {
    "acceso-libre": "6",
    "predoctoral": "10",
    "practicas": "11",
    "funcionario": "5",
    "laboral": "9",
    "duracion-determinada": "137",
}

VEREDICTOS = ("pendiente", "valida", "dudosa", "descartada")

# ---------------------------------------------------------------- utilidades

_ultima_peticion = 0.0


def ahora_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def plegar(texto: str) -> str:
    """Minusculas sin acentos conservando la longitud (indices reutilizables)."""
    return "".join(unicodedata.normalize("NFKD", c)[0] for c in texto).lower()


def texto_plano(fragmento: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", fragmento))).strip()


def a_entero(valor: str) -> int | None:
    digitos = re.sub(r"\D", "", valor or "")
    return int(digitos) if digitos else None


def fecha_iso(anio: int, mes: int, dia: int) -> str:
    try:
        return date(anio, mes, dia).isoformat()
    except ValueError:
        return ""


def parsear_fecha_listado(texto: str) -> str:
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto or "")
    return fecha_iso(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else ""


# ---------------------------------------------------------------- red

def _esperar_turno() -> None:
    global _ultima_peticion
    espera = MIN_INTERVALO - (time.monotonic() - _ultima_peticion)
    if espera > 0:
        time.sleep(espera)
    _ultima_peticion = time.monotonic()


def http_get(url: str, accept: str = "text/html") -> bytes | None:
    """Descarga una URL con rate-limit y reintentos suaves (429/5xx)."""
    for intento in range(1, 4):
        _esperar_turno()
        peticion = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": accept,
                "Accept-Language": "es,en;q=0.8",
            },
        )
        try:
            with urllib.request.urlopen(peticion, timeout=REQUEST_TIMEOUT) as respuesta:
                return respuesta.read()
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 502, 503, 504) and intento < 3:
                time.sleep(5 * intento)
                continue
            print(f"[aviso] {url} -> HTTP {error.code}", file=sys.stderr)
            return None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            print(f"[aviso] {url} -> {error}", file=sys.stderr)
            return None
    return None


def http_get_texto(url: str) -> str | None:
    cuerpo = http_get(url)
    return cuerpo.decode("utf-8", errors="replace") if cuerpo is not None else None


def descargar_pdf(destino: str) -> bytes | None:
    """Descarga un PDF oficial a traves de la redireccion de la sede (ticket)."""
    url = f"{REDIRECT_URL}?url={urllib.parse.quote(destino, safe='')}"
    return http_get(url, accept="application/pdf")


# ---------------------------------------------------------------- almacen

def cargar_index() -> dict:
    if INDEX_PATH.exists():
        try:
            datos = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
            if isinstance(datos, dict) and isinstance(datos.get("convocatorias"), dict):
                return datos
        except (json.JSONDecodeError, OSError):
            pass
    return {"version": 1, "actualizado": None, "convocatorias": {}}


def guardar_index(index: dict) -> None:
    CSIC_DIR.mkdir(parents=True, exist_ok=True)
    index["actualizado"] = ahora_iso()
    temporal = INDEX_PATH.with_suffix(".tmp")
    temporal.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporal.replace(INDEX_PATH)


def entrada(index: dict, id_: str) -> dict:
    return index["convocatorias"].setdefault(
        id_,
        {
            "id": id_,
            "titulo": "",
            "url": DETALLE_URL.format(id=id_),
            "ref": "",
            "fecha_publicacion": "",
            "estado": "",
            "tipo": "",
            "subtipo": "",
            "plazas": None,
            "sistema": "",
            "plazo": "",
            "primera_vez": ahora_iso(),
            "ultima_hidratacion": None,
            "documentos": [],
            "senales": {},
            "veredicto": "pendiente",
            "motivo": "",
            "grupo": "",
            "ubicacion": "",
            "notificada": False,
            "fecha_veredicto": None,
            "fecha_notificacion": None,
        },
    )


TERMINOS_VALENCIA = (
    "valencia",
    "provincia de valencia",
    "comunidad valenciana",
    "valenciana",
)


def cargar_centros() -> list[str]:
    if not CENTROS_PATH.exists():
        return []
    terminos = []
    for linea in CENTROS_PATH.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        terminos.append(plegar(linea))
    return sorted(set(terminos), key=len, reverse=True)


# ---------------------------------------------------------------- listado

FILA_TABLA_RE = re.compile(r"<tr>(.*?)</tr>", re.S)
CELDA_RE = re.compile(
    r'<td[^>]*class="[^"]*views-field-(?P<campo>[a-z-]+)[^"]*"[^>]*>(?P<valor>.*?)</td>',
    re.S,
)

ANCLA_RE = re.compile(
    r'<a href="(?P<href>/tramites/convocatorias-de-personal/convocatoria/(?P<id>\d+))"[^>]*>(?P<titulo>.*?)</a>',
    re.S,
)


def bloque_listado(html: str) -> str:
    """Aisla la vista filtrable: la pagina trae tambien un bloque de 'ultimas'."""
    marca = html.find("view-display-id-page_")
    if marca < 0:
        return html
    siguiente = html.find('<div class="view view-convocatorias', marca + 1)
    return html[marca:siguiente] if siguiente > 0 else html[marca:]


def parsear_listado(html: str) -> list[dict]:
    segmento = bloque_listado(html)
    filas: dict[str, dict] = {}
    for fila in FILA_TABLA_RE.finditer(segmento):
        celdas: dict[str, str] = {}
        href = ""
        for celda in CELDA_RE.finditer(fila.group(1)):
            campo = celda.group("campo")
            celdas[campo] = texto_plano(celda.group("valor"))
            if campo == "title":
                enlace = re.search(r'href="([^"]+)"', celda.group("valor"))
                href = enlace.group(1) if enlace else ""
        coincidencia = re.search(r"/convocatoria/(\d+)", href)
        if not coincidencia:
            continue
        id_ = coincidencia.group(1)
        filas[id_] = {
            "id": id_,
            "titulo": celdas.get("title", ""),
            "fecha": parsear_fecha_listado(celdas.get("field-fecha-publicacion", "")),
            "url": BASE_URL + href,
            "estado": celdas.get("field-estado", ""),
            "subtipo": celdas.get("field-subtipo", ""),
            "dirigido_a": celdas.get("field-dirigido-a", ""),
            "plazo": celdas.get("field-plazo-presentacion", ""),
        }
    if not filas:  # maquetacion cambiada: al menos no perder los enlaces
        for m in ANCLA_RE.finditer(segmento):
            filas.setdefault(
                m.group("id"),
                {
                    "id": m.group("id"),
                    "titulo": texto_plano(m.group("titulo")),
                    "fecha": "",
                    "url": BASE_URL + m.group("href"),
                    "estado": "",
                    "subtipo": "",
                    "dirigido_a": "",
                    "plazo": "",
                },
            )
    return list(filas.values())


def recoger_listado(
    desde: date | None,
    estados: tuple[str, ...] = (),
    subtipos: tuple[str, ...] = (),
    max_paginas: int = MAX_PAGINAS,
) -> list[dict]:
    vistas: dict[str, dict] = {}
    base: dict[str, str] = {}
    if desde:
        base["field_fecha_publicacion_value"] = desde.isoformat()
    if subtipos:
        base["field_subtipo_target_id"] = subtipos[0]

    for subtipo in (list(subtipos) or [None]):
        for estado in (list(estados) or [None]):
            parametros = dict(base)
            if subtipo:
                parametros["field_subtipo_target_id"] = subtipo
            if estado:
                parametros["field_estado_target_id"] = estado
            for pagina in range(max_paginas):
                consulta = urllib.parse.urlencode({**parametros, "page": pagina})
                html = http_get_texto(f"{LISTADO_URL}?{consulta}")
                if html is None:
                    break
                filas = parsear_listado(html)
                for fila in filas:
                    vistas.setdefault(fila["id"], fila)
                if not filas or 'rel="next"' not in html:
                    break
    return sorted(vistas.values(), key=lambda f: (f["fecha"], int(f["id"])), reverse=True)


# ---------------------------------------------------------------- detalle

CAMPOS_RE = re.compile(
    r'<span class="label">(?P<clave>[^<]+)</span>\s*<span class="value-field">(?P<valor>.*?)</span>',
    re.S,
)
DOCUMENTO_RE = re.compile(
    r'<a[^>]+href="(?P<href>[^"]*url-externa\?url=(?P<destino>[^"]+))"[^>]*>(?P<titulo>.*?)</a>',
    re.S,
)
ENLACE_EXTERNO_RE = re.compile(r'<a[^>]+href="(?P<href>https?://[^"]+)"[^>]*>(?P<titulo>.*?)</a>', re.S)


def _seccion(html: str, titulo: str) -> str:
    m = re.search(
        r'<h2 class="label">\s*' + re.escape(titulo) + r"\s*</h2>(.*?)</div>", html, re.S
    )
    return texto_plano(m.group(1)) if m else ""


def _documentos(html: str) -> list[dict]:
    documentos: dict[str, dict] = {}
    for m in DOCUMENTO_RE.finditer(html):
        destino = urllib.parse.unquote(htmllib.unescape(m.group("destino")))
        documentos.setdefault(
            destino,
            {
                "titulo": texto_plano(m.group("titulo")),
                "url": BASE_URL + htmllib.unescape(m.group("href")),
                "destino": destino,
                "pdf": ".pdf" in destino.lower(),
            },
        )
    for m in ENLACE_EXTERNO_RE.finditer(html):
        destino = htmllib.unescape(m.group("href"))
        if "boe.es" not in destino:
            continue
        documentos.setdefault(
            destino,
            {
                "titulo": texto_plano(m.group("titulo")),
                "url": destino,
                "destino": destino,
                "pdf": ".pdf" in destino.lower(),
            },
        )
    return list(documentos.values())


def parsear_detalle(html: str, id_: str) -> dict:
    m = re.search(
        r'<span class="field field--name-title[^"]*">(?P<titulo>.*?)</span>', html, re.S
    )
    if not m:
        m = re.search(r"<h1[^>]*>(?P<titulo>.*?)</h1>", html, re.S)
    titulo = texto_plano(m.group("titulo")) if m else f"Convocatoria {id_}"

    campos: dict[str, str] = {}
    for m in CAMPOS_RE.finditer(html):
        clave = texto_plano(m.group("clave")).rstrip(":").strip()
        campos.setdefault(clave, texto_plano(m.group("valor")))

    estado = re.search(r'<span class="estado-actual">(.*?)</span>', html, re.S)
    fecha = re.search(r'<time datetime="([^"]+)"', html)

    fecha_publicacion = ""
    if fecha:
        try:
            fecha_publicacion = datetime.fromisoformat(
                fecha.group(1).replace("Z", "+00:00")
            ).date().isoformat()
        except ValueError:
            fecha_publicacion = ""
    if not fecha_publicacion:
        fecha_publicacion = parsear_fecha_listado(campos.get("Fecha de publicación", ""))

    correos = []
    for correo in re.findall(r'<a href="mailto:[^"]*">([^<]+)</a>', html):
        correo = correo.strip()
        if "@" in correo and correo not in correos:
            correos.append(correo)

    ref = re.search(r"Ref\.?\s*(\d+)", titulo)

    return {
        "id": id_,
        "titulo": titulo,
        "url": DETALLE_URL.format(id=id_),
        "ref": ref.group(1) if ref else id_,
        "estado": texto_plano(estado.group(1)) if estado else campos.get("Estado", ""),
        "tipo": campos.get("Tipo", ""),
        "subtipo": campos.get("Subtipo", ""),
        "fecha_publicacion": fecha_publicacion,
        "plazas": a_entero(campos.get("Número de plazas", "")),
        "sistema": campos.get("Sistema de adjudicación", ""),
        "plazo": campos.get("Plazo de presentación", ""),
        "descripcion": _seccion(html, "Descripción"),
        "dirigido_a": _seccion(html, "Dirigido a:"),
        "contacto": ", ".join(correos),
        "documentos": _documentos(html),
    }


# ---------------------------------------------------------------- PDF

def pdftotext_disponible() -> bool:
    return shutil.which("pdftotext") is not None


def extraer_texto_pdf(pdf: bytes, max_paginas: int = MAX_PAGINAS_PDF) -> str:
    if not pdftotext_disponible():
        return ""
    carpeta = Path(tempfile.mkdtemp(prefix="csic-", dir=str(TMP_DIR)))
    ruta = carpeta / "documento.pdf"
    try:
        ruta.write_bytes(pdf)
        comando = ["pdftotext", "-layout"]
        if max_paginas > 0:
            comando += ["-f", "1", "-l", str(max_paginas)]
        comando += [str(ruta), "-"]
        resultado = subprocess.run(
            comando, capture_output=True, text=True, timeout=180, check=False
        )
        return resultado.stdout if resultado.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError) as error:
        print(f"[aviso] pdftotext -> {error}", file=sys.stderr)
        return ""
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)


TERMINOS_EXTRACTO = (
    ("tecnico superior", 4),
    ("titulado superior", 4),
    ("actividades tecnicas", 4),
    ("valencia", 4),
    ("comunidad valenciana", 4),
    ("subgrupo", 3),
    ("grupo", 3),
    ("convenio unico", 3),
    ("a1", 2),
    ("a2", 2),
    ("c1", 2),
    ("c2", 2),
    ("m1", 2),
    ("m2", 2),
    ("m3", 2),
    ("e1", 2),
    ("e2", 2),
    ("doctor", 2),
    ("licenciatura", 2),
    ("grado", 2),
    ("formacion profesional", 1),
    ("eso", 1),
    ("destino", 1),
    ("plazas", 1),
)

# Pies de firma y sellos que se repiten en cada pagina del PDF oficial.
RUIDO_RE = (
    re.compile(r"INFORME DE FIRMA.*?(?=https?://|$)", re.I),
    re.compile(r"Puede verificar la integridad de este documento[^.]*\.", re.I),
    re.compile(r"https?://sede\.administracion\.gob\.es\S*", re.I),
    re.compile(r"C\.?\s?S\.?\s?V\.?\s*:\s*\S+", re.I),
    re.compile(r"DIRECCI[OÓ]N DE VALIDACI[OÓ]N\s*:\s*\S+", re.I),
    re.compile(r"P\s?[aá]\s?g\s?i\s?n\s?a\s+\d+\s*\|\s*\d+", re.I),
    re.compile(
        r"FIRMANTE\(\d+\)\s*:[^|]*\|\s*FECHA\s*:\s*\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}\s*\|[^|]*",
        re.I,
    ),
    re.compile(r"Sello de Tiempo\s*:\s*\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}", re.I),
)


def limpiar_ruido(texto: str) -> str:
    for patron in RUIDO_RE:
        texto = patron.sub(" ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def extracto_relevante(texto: str, max_fragmentos: int = MAX_FRAGMENTOS) -> str:
    """Ventanas de contexto alrededor de los terminos que deciden el filtro.

    Prioriza las coincidencias fuertes (grupo, titulacion, Valencia) sobre las
    genericas y fusiona las ventanas que se solapan, para no repetir la misma
    frase una vez por palabra clave.
    """
    if not texto.strip():
        return ""

    paginas: list[tuple[int, str]] = []
    for numero, pagina in enumerate(texto.split("\f"), 1):
        limpia = limpiar_ruido(re.sub(r"\s+", " ", pagina))
        if limpia:
            paginas.append((numero, limpia))

    candidatos: list[tuple[int, int, int, int]] = []
    for numero, plano in paginas:
        plegado = plegar(plano)
        for termino, prioridad in TERMINOS_EXTRACTO:
            for m in re.finditer(re.escape(termino), plegado):
                candidatos.append(
                    (prioridad, numero, max(0, m.start() - 160), min(len(plano), m.end() + 220))
                )

    candidatos.sort(key=lambda c: (-c[0], c[1], c[2]))
    seleccionados: list[tuple[int, int, int, int]] = []
    for prioridad, numero, inicio, fin in candidatos:
        if any(
            numero == n and not (fin < i - 80 or inicio > f + 80)
            for _, n, i, f in seleccionados
        ):
            continue
        seleccionados.append((prioridad, numero, inicio, fin))
        if len(seleccionados) >= max_fragmentos:
            break

    seleccionados.sort(key=lambda c: (c[1], c[2]))
    por_pagina = dict(paginas)
    return "\n\n".join(
        f"[p. {n}] …{por_pagina[n][i:f].strip()}…" for _, n, i, f in seleccionados
    )


# ---------------------------------------------------------------- senales

GRUPOS_COMPATIBLES = (
    ("grupo B", r"\bgrupo\s+b\b"),
    ("grupo C1", r"\b(?:grupo|subgrupo)\s+c1\b"),
    ("C1", r"\bc1\b"),
    ("tecnico superior", r"\btecnic[oa]s?\s+superior(?:es)?\b"),
    (
        "titulado superior de actividades tecnicas y profesionales",
        r"\btitulad[oa]s?\s+superior\s+de\s+actividades\s+tecnicas\s+y\s+profesionales\b",
    ),
    ("tecnico especialista", r"\btecnic[oa]s?\s+especialista\b"),
)

GRUPOS_EXCLUYENTES = (
    ("doctorado", r"\bdoctor(?:ado|a|es)?\b"),
    ("licenciatura/grado", r"\b(?:licenciatura|grado\s+universitario|titulo\s+universitario)\b"),
    ("ESO/FP medio", r"\b(?:eso|fp\s+de\s+grado\s+medio|formacion\s+profesional\s+de\s+grado\s+medio)\b"),
)

CODIGO_GRUPO = r"(?:a1|a2|b|c1|c2|e)"
GRUPO_LISTADO_RE = re.compile(
    rf"\b(?:grupos?|subgrupos?)\s+({CODIGO_GRUPO}(?:\s*(?:,|y|/|e)\s*{CODIGO_GRUPO})*)\b"
)
# Equivalencias del IV Convenio Unico del personal laboral de la AGE:
# M1 titulado superior (A1), M2 titulado medio (A2), M3 tecnico superior (C1),
# E1 tecnico auxiliar (C2) y E2 auxiliar (E). El agente debe confirmarlas en el PDF.
GRUPO_CONVENIO_RE = re.compile(r"\bgrupos?\s+(?:profesional\s+)?(m1|m2|m3|e1|e2)\b")


def _clasificar_grupo(codigo: str) -> str:
    if codigo in ("b", "c1"):
        return "compatible"
    return "excluyente"


def calcular_senales(datos: dict, texto_pdf: str = "") -> dict:
    texto = "\n".join(
        [
            datos.get("titulo", ""),
            datos.get("descripcion", ""),
            datos.get("dirigido_a", ""),
            texto_pdf,
        ]
    )
    plano = plegar(texto)

    centros = sorted(set(TERMINOS_VALENCIA) | set(cargar_centros()), key=len, reverse=True)
    valencia = [t for t in centros if re.search(r"\b" + re.escape(t) + r"\b", plano)]

    compatibles: list[str] = []
    excluyentes: list[str] = []
    for codigo in re.findall(r"\b(a1|a2|b|c1|c2|e)\b", " ".join(GRUPO_LISTADO_RE.findall(plano))):
        (compatibles if _clasificar_grupo(codigo) == "compatible" else excluyentes).append(
            codigo.upper()
        )
    for codigo in GRUPO_CONVENIO_RE.findall(plano):
        etiqueta = f"Convenio {codigo.upper()}"
        (compatibles if codigo == "m3" else excluyentes).append(etiqueta)
    for etiqueta, patron in GRUPOS_COMPATIBLES:
        if re.search(patron, plano) and etiqueta not in compatibles:
            compatibles.append(etiqueta)
    for etiqueta, patron in GRUPOS_EXCLUYENTES:
        if re.search(patron, plano) and etiqueta not in excluyentes:
            excluyentes.append(etiqueta)

    compatibles = list(dict.fromkeys(compatibles))
    excluyentes = list(dict.fromkeys(excluyentes))
    solo_excluyente = bool(excluyentes) and not compatibles
    plazas = datos.get("plazas") or 0

    encaje = 30
    if valencia:
        encaje += 25
    if compatibles:
        encaje += 20
    if solo_excluyente:
        encaje -= 30
    if plazas > 1:
        encaje += 5
    if datos.get("estado") in ("Abierta", "Fase Inicial", "Convocatoria Vacantes"):
        encaje += 10
    encaje = max(0, min(100, encaje))

    return {
        "valencia": valencia,
        "grupos_compatibles": compatibles,
        "grupos_excluyentes": excluyentes,
        "solo_grupo_excluyente": solo_excluyente,
        "requiere_revision_grupo": bool(solo_excluyente and plazas > 1),
        "encaje": encaje,
    }


# ---------------------------------------------------------------- ficha

def yaml_valor(valor: object) -> str:
    if valor is None:
        return "null"
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, (int, float)):
        return str(valor)
    if isinstance(valor, (list, dict)):
        return json.dumps(valor, ensure_ascii=False)
    return json.dumps(str(valor), ensure_ascii=False)


def ruta_ficha(id_: str) -> Path:
    return FICHAS_DIR / f"{id_}.md"


def construir_ficha(registro: dict, extracto: str) -> str:
    senales = registro.get("senales", {})
    lineas = ["---"]
    for clave in (
        "id",
        "ref",
        "titulo",
        "url",
        "fecha_publicacion",
        "estado",
        "tipo",
        "subtipo",
        "plazas",
        "sistema",
        "plazo",
        "primera_vez",
        "ultima_hidratacion",
        "veredicto",
        "motivo",
        "grupo",
        "ubicacion",
        "notificada",
    ):
        lineas.append(f"{clave}: {yaml_valor(registro.get(clave))}")
    lineas.append(f"senal_valencia: {yaml_valor(senales.get('valencia', []))}")
    lineas.append(f"senal_grupos_compatibles: {yaml_valor(senales.get('grupos_compatibles', []))}")
    lineas.append(f"senal_grupos_excluyentes: {yaml_valor(senales.get('grupos_excluyentes', []))}")
    lineas.append(f"senal_solo_grupo_excluyente: {yaml_valor(senales.get('solo_grupo_excluyente'))}")
    lineas.append(f"senal_requiere_revision_grupo: {yaml_valor(senales.get('requiere_revision_grupo'))}")
    lineas.append(f"senal_encaje: {yaml_valor(senales.get('encaje'))}")
    lineas.append("---")
    lineas += [
        "",
        f"# {registro.get('titulo')}",
        "",
        f"- **Enlace:** {registro.get('url')}",
        f"- **Referencia:** {registro.get('ref')}",
        f"- **Estado:** {registro.get('estado') or 'No consta'}",
        f"- **Tipo / subtipo:** {registro.get('tipo') or 'No consta'} / {registro.get('subtipo') or 'No consta'}",
        f"- **Publicada:** {registro.get('fecha_publicacion') or 'No consta'}",
        f"- **Plazas:** {registro.get('plazas') if registro.get('plazas') is not None else 'No consta'}",
        f"- **Sistema:** {registro.get('sistema') or 'No consta'}",
        f"- **Plazo:** {registro.get('plazo') or 'No consta'}",
        f"- **Contacto:** {registro.get('contacto') or 'No consta'}",
        "",
        "## Descripción",
        "",
        registro.get("descripcion") or "No consta",
        "",
        "## Dirigido a",
        "",
        registro.get("dirigido_a") or "No consta",
        "",
        "## Documentos",
        "",
    ]
    documentos = registro.get("documentos", [])
    if documentos:
        for numero, documento in enumerate(documentos, 1):
            tipo = "pdf" if documento.get("pdf") else "html"
            lineas.append(
                f"{numero}. [{documento.get('titulo') or documento.get('destino')}]({documento.get('url')}) ({tipo})"
            )
    else:
        lineas.append("No consta")

    lineas += ["", "## Extracto del PDF de la convocatoria", ""]
    lineas.append(extracto or "No se pudo extraer texto del PDF.")
    lineas += ["", seccion_revision(registro), ""]
    return "\n".join(lineas)


def escribir_ficha(registro: dict, extracto: str) -> Path:
    FICHAS_DIR.mkdir(parents=True, exist_ok=True)
    ruta = ruta_ficha(registro["id"])
    ruta.write_text(construir_ficha(registro, extracto), encoding="utf-8")
    return ruta


def seccion_revision(registro: dict) -> str:
    return (
        "## Revisión del agente\n\n"
        f"- **Veredicto:** {registro.get('veredicto') or 'pendiente'}\n"
        f"- **Grupo:** {registro.get('grupo') or ''}\n"
        f"- **Ubicación:** {registro.get('ubicacion') or ''}\n"
        f"- **Motivo:** {registro.get('motivo') or ''}\n"
    )


def actualizar_ficha(registro: dict) -> None:
    """Refleja en la ficha el veredicto y el aviso que el agente acaba de anotar."""
    ruta = ruta_ficha(registro["id"])
    if not ruta.exists():
        return
    texto = ruta.read_text(encoding="utf-8")
    for clave in ("veredicto", "motivo", "grupo", "ubicacion", "notificada"):
        texto = re.sub(
            rf"^{clave}: .*$",
            lambda _m, c=clave: f"{c}: {yaml_valor(registro.get(c))}",
            texto,
            count=1,
            flags=re.M,
        )
    texto = re.sub(
        r"## Revisión del agente\n.*\Z", seccion_revision(registro), texto, flags=re.S
    )
    ruta.write_text(texto, encoding="utf-8")


# ---------------------------------------------------------------- comandos

def cmd_listar(args: argparse.Namespace) -> int:
    desde = _desde(args)
    estados = tuple(_resolver(ESTADOS, e, "estado") for e in args.estado)
    subtipos = tuple(_resolver(SUBTIPOS, s, "subtipo") for s in args.subtipo)
    filas = recoger_listado(desde, estados, subtipos, args.paginas)

    index = cargar_index()
    if not args.todas:
        filas = [f for f in filas if f["id"] not in index["convocatorias"]]

    if args.formato == "json":
        print(json.dumps(filas, ensure_ascii=False, indent=2))
    else:
        for fila in filas:
            print(f"{fila['id']}\t{fila['fecha'] or 'No consta'}\t{fila['titulo']}")
        print(f"\n{len(filas)} convocatoria(s)", file=sys.stderr)
    return 0


def cmd_hidratar(args: argparse.Namespace) -> int:
    index = cargar_index()
    filas_por_id: dict[str, dict] = {}
    if args.ids:
        ids = args.ids
    else:
        desde = _desde(args)
        estados = tuple(_resolver(ESTADOS, e, "estado") for e in args.estado)
        filas_por_id = {
            fila["id"]: fila
            for fila in recoger_listado(desde, estados, (), args.paginas)
        }
        ids = list(filas_por_id)

    hidratadas, omitidas, errores = 0, 0, []
    for id_ in ids:
        registro = entrada(index, id_)
        if ruta_ficha(id_).exists() and not args.refrescar:
            omitidas += 1
            continue
        print(f"[hidratar] {id_}", file=sys.stderr)
        html = http_get_texto(DETALLE_URL.format(id=id_))
        if html is None:
            errores.append({"id": id_, "motivo": "no se pudo descargar la ficha"})
            continue
        datos = parsear_detalle(html, id_)
        fila = filas_por_id.get(id_, {})
        for campo, clave in (
            ("fecha_publicacion", "fecha"),
            ("dirigido_a", "dirigido_a"),
            ("estado", "estado"),
            ("subtipo", "subtipo"),
        ):
            if not datos.get(campo) and fila.get(clave):
                datos[campo] = fila[clave]
        documentos = datos.pop("documentos")
        textos_pdf: list[str] = []

        if not args.sin_pdf:
            if not pdftotext_disponible():
                print("[aviso] pdftotext no esta instalado: se guardan los enlaces sin texto", file=sys.stderr)
            intentos = 0
            for numero, documento in enumerate(documentos, 1):
                if not documento.get("pdf") or not _pdf_relevante(documento.get("titulo", "")):
                    continue
                if intentos >= args.max_pdfs:
                    break
                intentos += 1
                cache = PDFS_DIR / f"{id_}-{numero}.txt"
                if cache.exists() and not args.refrescar:
                    documento["cache"] = str(cache.relative_to(DATA_DIR))
                    textos_pdf.append(cache.read_text(encoding="utf-8", errors="replace"))
                    continue
                if not pdftotext_disponible():
                    continue
                pdf = descargar_pdf(documento["destino"])
                if pdf is None:
                    continue
                texto = extraer_texto_pdf(pdf, args.max_paginas_pdf)
                if texto:
                    PDFS_DIR.mkdir(parents=True, exist_ok=True)
                    cache.write_text(texto, encoding="utf-8")
                    documento["cache"] = str(cache.relative_to(DATA_DIR))
                    textos_pdf.append(texto)

        texto_pdf = "\n".join(textos_pdf)
        registro.update(
            {
                "titulo": datos["titulo"],
                "url": datos["url"],
                "ref": datos["ref"],
                "fecha_publicacion": datos["fecha_publicacion"],
                "estado": datos["estado"],
                "tipo": datos["tipo"],
                "subtipo": datos["subtipo"],
                "plazas": datos["plazas"],
                "sistema": datos["sistema"],
                "plazo": datos["plazo"],
                "descripcion": datos["descripcion"],
                "dirigido_a": datos["dirigido_a"],
                "contacto": datos["contacto"],
                "documentos": documentos,
                "ultima_hidratacion": ahora_iso(),
                "senales": calcular_senales(datos, texto_pdf),
            }
        )
        escribir_ficha(registro, extracto_relevante(texto_pdf))
        guardar_index(index)
        hidratadas += 1

    print(
        json.dumps(
            {"hidratadas": hidratadas, "omitidas": omitidas, "errores": errores},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_pendientes(args: argparse.Namespace) -> int:
    index = cargar_index()
    pendientes = [
        {**registro, "ficha": str(ruta_ficha(id_))}
        for id_, registro in index["convocatorias"].items()
        if registro.get("veredicto", "pendiente") == "pendiente"
    ]
    pendientes.sort(key=lambda r: (r.get("senales", {}).get("encaje", 0), r.get("fecha_publicacion", "")), reverse=True)
    if args.formato == "json":
        print(json.dumps(pendientes, ensure_ascii=False, indent=2))
    else:
        for registro in pendientes:
            senales = registro.get("senales", {})
            print(
                f"{registro['id']}\tencaje={senales.get('encaje', 0)}\t"
                f"{registro.get('fecha_publicacion') or 'No consta'}\t{registro.get('titulo')}"
            )
        print(f"\n{len(pendientes)} pendiente(s)", file=sys.stderr)
    return 0


def cmd_veredicto(args: argparse.Namespace) -> int:
    index = cargar_index()
    if args.id not in index["convocatorias"]:
        print(f"[error] {args.id} no esta en el indice; hidrátela primero", file=sys.stderr)
        return 1
    if args.estado in ("dudosa", "descartada") and not args.motivo:
        print(f"[error] --motivo es obligatorio para el veredicto {args.estado}", file=sys.stderr)
        return 1
    registro = index["convocatorias"][args.id]
    registro["veredicto"] = args.estado
    registro["motivo"] = args.motivo or ""
    if args.grupo is not None:
        registro["grupo"] = args.grupo
    if args.ubicacion is not None:
        registro["ubicacion"] = args.ubicacion
    registro["fecha_veredicto"] = ahora_iso()
    if args.estado == "pendiente":
        registro["fecha_veredicto"] = None
    guardar_index(index)
    actualizar_ficha(registro)
    print(json.dumps({"id": args.id, "veredicto": args.estado}, ensure_ascii=False))
    return 0


def cmd_notificar(args: argparse.Namespace) -> int:
    index = cargar_index()
    registro = index["convocatorias"].get(args.id)
    if not registro:
        print(f"[error] {args.id} no esta en el indice", file=sys.stderr)
        return 1
    if registro.get("veredicto") not in ("valida", "dudosa"):
        print("[error] solo se avisa de convocatorias validas o dudosas", file=sys.stderr)
        return 1
    if registro.get("notificada") and not args.repetir:
        print(json.dumps({"ok": True, "omitida": True, "motivo": "ya notificada"}, ensure_ascii=False))
        return 0
    if not NOTIFICADOR.exists():
        print(f"[error] no existe el notificador: {NOTIFICADOR}", file=sys.stderr)
        return 1

    comando = [
        sys.executable,
        str(NOTIFICADOR),
        "convocatoria",
        "--titulo",
        registro.get("titulo", ""),
        "--ref",
        str(registro.get("ref", "")),
        "--url",
        registro.get("url", ""),
        "--veredicto",
        registro["veredicto"],
        "--motivo",
        registro.get("motivo", ""),
        "--tipo",
        registro.get("tipo", ""),
        "--subtipo",
        registro.get("subtipo", ""),
        "--grupo",
        registro.get("grupo", ""),
        "--ubicacion",
        registro.get("ubicacion", ""),
        "--publicada",
        registro.get("fecha_publicacion", ""),
        "--plazo",
        registro.get("plazo", ""),
    ]
    if registro.get("plazas") is not None:
        comando += ["--plazas", str(registro["plazas"])]
    if args.sonda:
        comando.append("--sonda")

    resultado = subprocess.run(comando, capture_output=True, text=True, check=False)
    salida = resultado.stdout.strip()
    print(salida or json.dumps({"ok": False, "motivo": resultado.stderr.strip()}, ensure_ascii=False))
    try:
        aviso = json.loads(salida.splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        return 0
    if aviso.get("ok") and not args.sonda:
        registro["notificada"] = True
        registro["fecha_notificacion"] = ahora_iso()
        guardar_index(index)
        actualizar_ficha(registro)
    return 0


def cmd_marcar_notificada(args: argparse.Namespace) -> int:
    index = cargar_index()
    registro = index["convocatorias"].get(args.id)
    if not registro:
        print(f"[error] {args.id} no esta en el indice", file=sys.stderr)
        return 1
    registro["notificada"] = not args.desmarcar
    registro["fecha_notificacion"] = None if args.desmarcar else ahora_iso()
    guardar_index(index)
    actualizar_ficha(registro)
    print(
        json.dumps(
            {"id": args.id, "notificada": registro["notificada"]}, ensure_ascii=False
        )
    )
    return 0


def cmd_pdf(args: argparse.Namespace) -> int:
    index = cargar_index()
    registro = index["convocatorias"].get(args.id)
    if not registro:
        print(f"[error] {args.id} no esta en el indice", file=sys.stderr)
        return 1

    if args.url:
        documento = {"titulo": "URL indicada", "destino": args.url, "pdf": ".pdf" in args.url.lower()}
        numero = 0
    else:
        documentos = registro.get("documentos", [])
        if not 1 <= args.indice <= len(documentos):
            print(f"[error] --indice fuera de rango (1..{len(documentos)})", file=sys.stderr)
            return 1
        numero = args.indice
        documento = documentos[numero - 1]

    if not documento.get("pdf"):
        print("[error] el documento no es un PDF", file=sys.stderr)
        return 1

    cache = PDFS_DIR / f"{args.id}-{numero}.txt" if numero else None
    if cache and cache.exists() and not args.forzar:
        texto = cache.read_text(encoding="utf-8", errors="replace")
        if args.paginas > 0:
            texto = "\f".join(texto.split("\f")[: args.paginas])
    else:
        if not pdftotext_disponible():
            print("[error] pdftotext no esta instalado", file=sys.stderr)
            return 1
        pdf = descargar_pdf(documento["destino"])
        if pdf is None:
            return 1
        texto = extraer_texto_pdf(pdf, args.paginas)
        if cache:
            PDFS_DIR.mkdir(parents=True, exist_ok=True)
            cache.write_text(texto, encoding="utf-8")

    print(extracto_relevante(texto) if args.extracto else texto)
    return 0


def cmd_informe(args: argparse.Namespace) -> int:
    index = cargar_index()
    desde = args.desde or date.today().isoformat()
    registros = [
        r
        for r in index["convocatorias"].values()
        if r.get("veredicto") == "pendiente"
        or (r.get("ultima_hidratacion") or "")[:10] >= desde
        or (r.get("fecha_veredicto") or "")[:10] >= desde
    ]
    registros.sort(key=lambda r: (r.get("fecha_publicacion", ""), int(r["id"])), reverse=True)

    def tabla(veredicto: str) -> list[str]:
        filas = [r for r in registros if r.get("veredicto") == veredicto]
        if not filas:
            return ["Ninguna.", ""]
        lineas = [
            "| Ref | Convocatoria | Publicada | Plazas | Grupo | Ubicación | Notificada | Motivo |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for r in filas:
            lineas.append(
                "| {ref} | [{titulo}]({url}) | {fecha} | {plazas} | {grupo} | {ubicacion} | {notificada} | {motivo} |".format(
                    ref=r.get("ref", r["id"]),
                    titulo=(r.get("titulo") or "").replace("|", "\\|"),
                    url=r.get("url", ""),
                    fecha=r.get("fecha_publicacion") or "No consta",
                    plazas=r.get("plazas") if r.get("plazas") is not None else "No consta",
                    grupo=(r.get("grupo") or "No consta").replace("|", "\\|"),
                    ubicacion=(r.get("ubicacion") or "No consta").replace("|", "\\|"),
                    notificada="sí" if r.get("notificada") else "no",
                    motivo=(r.get("motivo") or "").replace("|", "\\|"),
                )
            )
        return lineas + [""]

    hoy = date.today()
    salida = CSIC_DIR / hoy.strftime("%Y%m%d")
    salida.mkdir(parents=True, exist_ok=True)
    nombre = f"csic-{datetime.now().strftime('%H%M')}.md"
    ruta = salida / nombre
    if ruta.exists():
        ruta = salida / f"csic-{datetime.now().strftime('%H%M%S')}.md"

    lineas = [
        f"# Convocatorias CSIC por encaje — {hoy.isoformat()}",
        "",
        "> Uso interno. No se envía a ningún organismo.",
        "",
        "## Criterios usados",
        "",
        "- **Fuente:** sede electrónica del CSIC (`https://sede.csic.gob.es/tramites/convocatorias-de-personal`).",
        f"- **Ventana de revisión:** desde {desde}.",
        "- **Geografía:** Valencia (provincia); fuera de ella se descarta.",
        "- **Grupo profesional:** Grupo B, Subgrupo C1, Técnico Superior, Titulado Superior de Actividades Técnicas y Profesionales (o equivalentes C1/B). Se descarta Doctorado, A1/A2 y C2/E salvo que haya varias plazas y alguna cumpla.",
        "- **Orden:** fecha de publicación descendente.",
        "",
        "## Resumen",
        "",
        f"- Válidas: {sum(1 for r in registros if r.get('veredicto') == 'valida')}",
        f"- Dudas: {sum(1 for r in registros if r.get('veredicto') == 'dudosa')}",
        f"- Descartadas: {sum(1 for r in registros if r.get('veredicto') == 'descartada')}",
        f"- Pendientes: {sum(1 for r in registros if r.get('veredicto') == 'pendiente')}",
        "",
        "## Válidas",
        "",
    ]
    lineas += tabla("valida")
    lineas += ["## Dudas", ""] + tabla("dudosa")
    lineas += ["## Descartadas", ""] + tabla("descartada")
    lineas += ["## Pendientes", ""] + tabla("pendiente")
    lineas += [
        "## Fuentes",
        "",
        "| Dato | Fuente | Fecha |",
        "|---|---|---|",
        f"| Convocatorias | Sede electrónica del CSIC | {hoy.isoformat()} |",
        "",
    ]
    ruta.write_text("\n".join(lineas), encoding="utf-8")
    print(str(ruta))
    return 0


def cmd_estado(args: argparse.Namespace) -> int:
    index = cargar_index()
    registros = list(index["convocatorias"].values())
    recuento = {veredicto: 0 for veredicto in VEREDICTOS}
    for registro in registros:
        recuento[registro.get("veredicto", "pendiente")] = (
            recuento.get(registro.get("veredicto", "pendiente"), 0) + 1
        )
    datos = {
        "total": len(registros),
        **recuento,
        "notificadas": sum(1 for r in registros if r.get("notificada")),
        "actualizado": index.get("actualizado"),
    }
    if args.formato == "json":
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    else:
        print(
            " · ".join(f"{clave}: {valor}" for clave, valor in datos.items() if valor is not None)
        )
    return 0


def cmd_ver(args: argparse.Namespace) -> int:
    ruta = ruta_ficha(args.id)
    if not ruta.exists():
        print(f"[error] no existe la ficha {ruta}", file=sys.stderr)
        return 1
    print(ruta.read_text(encoding="utf-8"))
    return 0


# ---------------------------------------------------------------- ayudas CLI

def _desde(args: argparse.Namespace) -> date | None:
    if getattr(args, "desde", None):
        return date.fromisoformat(args.desde)
    dias = getattr(args, "dias", DEFAULT_DIAS)
    return date.today() - timedelta(days=dias) if dias > 0 else None


def _resolver(mapa: dict[str, str], valor: str, nombre: str) -> str:
    if valor.isdigit():
        return valor
    clave = valor.strip().lower()
    if clave in mapa:
        return mapa[clave]
    print(f"[error] {nombre} desconocido: {valor}", file=sys.stderr)
    raise SystemExit(2)


def _pdf_relevante(titulo: str) -> bool:
    plano = plegar(titulo)
    if "anexo" in plano:
        return False
    return "convocatoria" in plano or "resolucion" in plano


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    comun = argparse.ArgumentParser(add_help=False)
    comun.add_argument("--dias", type=int, default=DEFAULT_DIAS, help=f"ventana en dias ({DEFAULT_DIAS}); 0 = sin límite")
    comun.add_argument("--desde", help="fecha YYYY-MM-DD (tiene prioridad sobre --dias)")
    comun.add_argument("--estado", action="append", default=[], help="estado del listado (nombre o id); repetible")
    comun.add_argument("--paginas", type=int, default=MAX_PAGINAS, help=f"máximo de páginas del listado ({MAX_PAGINAS})")

    listar = sub.add_parser("listar", parents=[comun], help="listar convocatorias nuevas del listado")
    listar.add_argument("--subtipo", action="append", default=[], help="subtipo del listado (nombre o id); repetible")
    listar.add_argument("--todas", action="store_true", help="incluir las ya registradas")
    listar.add_argument("--formato", choices=["json", "tabla"], default="json")
    listar.set_defaults(func=cmd_listar)

    hidratar = sub.add_parser("hidratar", parents=[comun], help="descargar ficha y PDF de cada convocatoria")
    hidratar.add_argument("ids", nargs="*", help="IDs concretos (vacío = todo el listado)")
    hidratar.add_argument("--refrescar", action="store_true", help="volver a descargar aunque exista la ficha")
    hidratar.add_argument("--sin-pdf", action="store_true", help="no descargar los PDF de la convocatoria")
    hidratar.add_argument("--max-pdfs", type=int, default=MAX_PDFS, help=f"PDF por convocatoria ({MAX_PDFS})")
    hidratar.add_argument("--max-paginas-pdf", type=int, default=MAX_PAGINAS_PDF, help=f"páginas por PDF ({MAX_PAGINAS_PDF})")
    hidratar.set_defaults(func=cmd_hidratar)

    pendientes = sub.add_parser("pendientes", help="convocatorias sin veredicto")
    pendientes.add_argument("--formato", choices=["json", "tabla"], default="json")
    pendientes.set_defaults(func=cmd_pendientes)

    veredicto = sub.add_parser("veredicto", help="anotar el juicio final del agente")
    veredicto.add_argument("id")
    veredicto.add_argument("--estado", required=True, choices=VEREDICTOS)
    veredicto.add_argument("--motivo", default="", help="obligatorio para dudosa y descartada")
    veredicto.add_argument("--grupo", default=None)
    veredicto.add_argument("--ubicacion", default=None)
    veredicto.set_defaults(func=cmd_veredicto)

    notificar = sub.add_parser("notificar", help="enviar el aviso de Telegram de una convocatoria")
    notificar.add_argument("id")
    notificar.add_argument("--sonda", action="store_true", help="mostrar el mensaje sin enviarlo")
    notificar.add_argument("--repetir", action="store_true", help="reenviar aunque ya esté notificada")
    notificar.set_defaults(func=cmd_notificar)

    marcar = sub.add_parser(
        "marcar-notificada", help="marcar o desmarcar el aviso de una convocatoria"
    )
    marcar.add_argument("id")
    marcar.add_argument("--desmarcar", action="store_true", help="volver a dejarla pendiente de aviso")
    marcar.set_defaults(func=cmd_marcar_notificada)

    pdf = sub.add_parser("pdf", help="texto de un PDF enlazado en la ficha")
    pdf.add_argument("id")
    pdf.add_argument("--indice", type=int, default=1, help="número de documento de la ficha (1-based)")
    pdf.add_argument("--url", help="URL directa de un PDF (alternativa a --indice)")
    pdf.add_argument("--paginas", type=int, default=0, help="máximo de páginas (0 = todas)")
    pdf.add_argument("--extracto", action="store_true", help="solo las ventanas relevantes")
    pdf.add_argument("--forzar", action="store_true", help="ignorar el texto cacheado")
    pdf.set_defaults(func=cmd_pdf)

    informe = sub.add_parser("informe", help="escribir el informe markdown de la ejecución")
    informe.add_argument("--desde", help="fecha YYYY-MM-DD (por defecto hoy)")
    informe.set_defaults(func=cmd_informe)

    estado = sub.add_parser("estado", help="recuento del índice")
    estado.add_argument("--formato", choices=["json", "texto"], default="json")
    estado.set_defaults(func=cmd_estado)

    ver = sub.add_parser("ver", help="mostrar la ficha de una convocatoria")
    ver.add_argument("id")
    ver.set_defaults(func=cmd_ver)

    return parser


def main() -> int:
    args = construir_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
