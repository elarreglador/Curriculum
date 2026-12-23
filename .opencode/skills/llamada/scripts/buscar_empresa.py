#!/usr/bin/env python3
"""Busca empresas parecidas entre las candidaturas y ofertas registradas.

Pensado para una llamada inesperada: tolera errores de escritura, acentos,
sufijos societarios y nombres parciales. Nunca bloquea: devuelve siempre
los mejores candidatos con su puntuación, para que el agente decida.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

# Palabras que no identifican a la empresa: se descartan para comparar.
SUFIJOS = (
    "s.l.u.", "s.a.u.", "s.l.", "s.a.", "slu", "sau", "sl", "sa",
    "inc", "ltd", "gmbh", "corp", "corporation", "group", "grupo",
    "holdings", "holding",
)
GENERICOS = (
    "sistemas", "soluciones", "technologies", "tecnologias", "technology",
    "consulting", "services", "servicios", "digital", "software",
)

UMBRAL_CLARA = 80
UMBRAL_DUDOSA = 60


@dataclass
class Candidato:
    """Una empresa localizada, con todos sus alias y fuentes."""

    clave: str
    nombres: set[str] = field(default_factory=set)
    fuentes: set[str] = field(default_factory=set)
    directorio: str | None = None
    puntuacion: int = 0

    @property
    def nombre(self) -> str:
        """Alias más «natural» para mostrar: no todo en mayúsculas ni minúsculas, y largo."""
        return max(
            self.nombres,
            key=lambda n: (not n.isupper(), not n.islower(), len(n), n),
        )

    def to_dict(self) -> dict:
        fuentes = sorted(self.fuentes, key=lambda f: (not f.startswith("output/"), f))
        return {
            "nombre": self.nombre,
            "puntuacion": self.puntuacion,
            "nivel": nivel(self.puntuacion),
            "directorio": self.directorio,
            "fuentes": fuentes[:6],
            "fuentes_total": len(fuentes),
        }


def normalizar(texto: str) -> str:
    """Minúsculas, sin acentos y con la puntuación colapsada a espacios."""
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-z0-9]+", " ", texto.lower())
    return re.sub(r"\s+", " ", texto).strip()


def nucleo(texto: str) -> str:
    """Nombre normalizado sin sufijos societarios ni palabras genéricas."""
    descartadas = set(SUFIJOS) | set(GENERICOS)
    palabras = [p for p in normalizar(texto).split() if p not in descartadas]
    return " ".join(palabras) or normalizar(texto)


def nivel(puntuacion: int) -> str:
    if puntuacion >= UMBRAL_CLARA:
        return "clara"
    if puntuacion >= UMBRAL_DUDOSA:
        return "dudosa"
    return "baja"


def puntuar(consulta: str, candidato: str) -> int:
    """Similitud 0-100 entre dos nombres, tolerante a errores y nombres parciales."""
    a, b = nucleo(consulta), nucleo(candidato)
    if not a or not b:
        return 0
    if a == b:
        return 100

    similitud = SequenceMatcher(None, a, b).ratio()

    tokens_a, tokens_b = set(a.split()), set(b.split())
    contencion = 0.0
    if tokens_a <= tokens_b or tokens_b <= tokens_a:
        corto, largo = (a, b) if tokens_a <= tokens_b else (b, a)
        contencion = len(corto) / len(largo)

    # «indra» frente a «indra group»: el prefijo ya es una coincidencia clara.
    prefijo = 0.9 if b.startswith(a + " ") or a.startswith(b + " ") else 0.0

    return round(100 * max(similitud, contencion, prefijo))


def empresas_de_informe(path: Path) -> list[str]:
    """Extrae nombres de empresa de las tablas y viñetas de un informe Markdown."""
    nombres: list[str] = []
    cabecera: list[str] | None = None
    try:
        lineas = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return nombres

    for linea in lineas:
        linea = linea.strip()
        if linea.startswith("|"):
            celdas = [c.strip() for c in linea.strip("|").split("|")]
            if cabecera is None:
                if any(c.lower() == "empresa" for c in celdas):
                    cabecera = [c.lower() for c in celdas]
                continue
            if all(re.fullmatch(r":?-{3,}:?", c) for c in celdas):
                continue
            indice = cabecera.index("empresa")
            if indice < len(celdas) and celdas[indice]:
                nombres.append(celdas[indice])
        else:
            cabecera = None
            coincidencia = re.match(r"^- \*\*(.+?)\*\*", linea)
            if coincidencia:
                nombres.append(coincidencia.group(1))
    return nombres


def recoger(raiz: Path) -> dict[str, Candidato]:
    """Indexa empresas de output/, ofertas/*.md, envios.json y empresas.json."""
    por_clave: dict[str, Candidato] = {}

    def anadir(nombre: str, fuente: str, directorio: str | None = None) -> None:
        nombre = (nombre or "").strip()
        clave = nucleo(nombre)
        if not nombre or not clave or nombre.endswith(":"):
            return
        if clave in {"ninguna", "pendiente", "no se inventa", "sin responder"}:
            return
        candidato = por_clave.setdefault(clave, Candidato(clave=clave))
        candidato.nombres.add(nombre)
        # «achm hotels (Grand Hotel Centenari)»: el paréntesis también identifica.
        for extra in re.findall(r"\(([^)]+)\)", nombre):
            if extra.strip():
                candidato.nombres.add(extra.strip())
        candidato.fuentes.add(fuente)
        if directorio:
            actual = candidato.directorio
            # Preferir siempre un directorio que exista y, entre ellos, el más reciente.
            existe = (raiz / directorio).is_dir()
            actual_existe = bool(actual) and (raiz / actual).is_dir()
            if not actual or (existe and (not actual_existe or directorio > actual)):
                candidato.directorio = directorio

    salida = raiz / "output"
    if salida.is_dir():
        for directorio in sorted(salida.iterdir()):
            if not directorio.is_dir():
                continue
            coincidencia = re.match(r"^\d{8}-(.+)$", directorio.name)
            if not coincidencia:
                continue
            nombre = coincidencia.group(1).replace("-", " ").strip()
            anadir(nombre, str(directorio.relative_to(raiz)), str(directorio.relative_to(raiz)))

    envios = raiz / "ofertas" / "envios.json"
    if envios.is_file():
        try:
            datos = json.loads(envios.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            datos = {}
        for envio in datos.get("envios", []) if isinstance(datos, dict) else []:
            anadir(
                envio.get("empresa", ""),
                str(envios.relative_to(raiz)),
                envio.get("directorio"),
            )

    empresas = raiz / "ofertas" / "empresas.json"
    if empresas.is_file():
        try:
            datos = json.loads(empresas.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            datos = []
        registros = datos if isinstance(datos, list) else datos.get("empresas", [])
        for registro in registros:
            if isinstance(registro, dict):
                anadir(registro.get("nombre", ""), str(empresas.relative_to(raiz)))

    for informe in sorted(raiz.glob("ofertas/*/*.md")):
        for nombre in empresas_de_informe(informe):
            anadir(nombre, str(informe.relative_to(raiz)))

    return por_clave


def buscar(raiz: Path, consulta: str, limite: int = 3) -> dict:
    candidatos = list(recoger(raiz).values())
    for candidato in candidatos:
        candidato.puntuacion = max(puntuar(consulta, nombre) for nombre in candidato.nombres)
    candidatos.sort(key=lambda c: (-c.puntuacion, c.nombre))

    mejores = candidatos[: max(1, limite)]
    return {
        "consulta": consulta,
        "mejor": mejores[0].to_dict() if mejores else None,
        "nivel": nivel(mejores[0].puntuacion) if mejores else "baja",
        "candidatos": [c.to_dict() for c in mejores],
    }


def formatear(resultado: dict) -> str:
    lineas = [f"Consulta: «{resultado['consulta']}»"]
    if not resultado["candidatos"]:
        lineas.append("Sin candidatos: no hay empresas registradas en output/ ni en ofertas/.")
        return "\n".join(lineas)

    if resultado["nivel"] == "baja":
        lineas.append("Sin coincidencia clara; aun así, los más parecidos:")
    lineas.append("")
    for posicion, candidato in enumerate(resultado["candidatos"], 1):
        lineas.append(
            f"{posicion}. {candidato['nombre']}  {candidato['puntuacion']}/100 ({candidato['nivel']})"
        )
        if candidato["directorio"]:
            lineas.append(f"   directorio: {candidato['directorio']}")
        if candidato["fuentes"]:
            resto = candidato["fuentes_total"] - len(candidato["fuentes"])
            sufijo = f" (+{resto} más)" if resto > 0 else ""
            lineas.append(f"   fuentes: {', '.join(candidato['fuentes'])}{sufijo}")
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Busca empresas parecidas entre candidaturas y ofertas (tolera errores)."
    )
    parser.add_argument("consulta", help="Nombre de la empresa, aunque esté mal escrito.")
    parser.add_argument("--raiz", default=".", help="Raíz del proyecto (por defecto, el directorio actual).")
    parser.add_argument("--limite", type=int, default=3, help="Cuántos candidatos devolver (3 por defecto).")
    parser.add_argument("--json", action="store_true", help="Salida JSON para el agente.")
    args = parser.parse_args(argv)

    raiz = Path(args.raiz).expanduser().resolve()
    if not raiz.is_dir():
        print(f"error: la raíz no existe: {raiz}", file=sys.stderr)
        return 2

    resultado = buscar(raiz, args.consulta, args.limite)
    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    else:
        print(formatear(resultado))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
