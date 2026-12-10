---
name: csic-convocatorias
description: Revisa las convocatorias de personal publicadas en la sede electrónica del CSIC, hidrata una ficha por convocatoria, descarta las que quedan fuera de la provincia de Valencia o no encajan en el grupo profesional B/C1/Técnico Superior y avisa por Telegram de cada válida o dudosa nueva. Genera un informe en convocatorias/csic/YYYYMMDD/.
---

# csic-convocatorias

Seguimiento de las convocatorias de personal del CSIC
(`https://sede.csic.gob.es/tramites/convocatorias-de-personal`). El script
recoge, hidrata, deduplica y calcula señales; **el agente decide** si la
convocatoria es válida, dudosa o descartada y lo anota en el índice.

## Principio de diseño

El script resuelve **solo lo estructurado y determinista**: pedir el listado,
entrar en cada ficha, extraer los campos, descargar el PDF de la convocatoria y
guardar un archivo por ID. Todo lo **cualitativo** (si el destino está en
Valencia, si el grupo profesional encaja de verdad) lo decide el agente leyendo
la ficha y, cuando hace falta, el texto del PDF.

Motivo: la ubicación y el grupo profesional no son campos de la ficha; viven en
texto libre y en los anexos. Una regla rígida descartaría convocatorias válidas
o avisaría de falsas. El script ordena por encaje; el agente juzga.

## Cuándo usar esta skill

- El usuario pide revisar las convocatorias del CSIC.
- Se ejecuta la rutina diaria de `buscar-csic-diario.sh`.
- Se quiere recuperar una convocatoria concreta ya vista
  (`convocatorias.py ver <id>`).

## Fuente

| Fuente | Uso | Límite conocido |
|---|---|---|
| Sede electrónica del CSIC | **La única fuente.** Listado paginado y ficha de cada convocatoria | Drupal 9 sin endpoint JSON: se lee HTML |
| PDF oficiales (`bambu.csic.es`) | Texto de la convocatoria y de los anexos | Solo se descargan por la redirección de la sede (lleva ticket) |

No se consultan LinkedIn ni otros portales para esta skill. `ofertas/` queda
para las ofertas de empresas; esto vive en `convocatorias/`.

## Comandos

```bash
S=.opencode/skills/csic-convocatorias/scripts/convocatorias.py

# 1. listar las nuevas de la ventana (no toca la red de fichas)
python3 $S listar --dias 30 --formato tabla

# 2. hidratar: ficha + PDF de la convocatoria (una sola vez por ID)
python3 $S hidratar --dias 30

# 3. cola de revisión ordenada por encaje heurístico
python3 $S pendientes --formato tabla

# 4. anotar el juicio final (--motivo obligatorio en dudosa y descartada)
python3 $S veredicto 38247 --estado valida --grupo "C1" --ubicacion "Valencia" --motivo "..."
python3 $S veredicto 38247 --estado dudosa --motivo "destino multidestino; revisar Anexo I"
python3 $S veredicto 38247 --estado descartada --motivo "grupo M2 (A2) exclusivo"

# 5. avisar por Telegram (una vez por válida o dudosa)
python3 $S notificar 38247
python3 $S notificar 38247 --sonda        # solo muestra el mensaje
python3 $S notificar 38247 --repetir      # reenvía aunque ya estuviera notificada

# 6. informe de la ejecución
python3 $S informe
python3 $S informe --desde 2026-12-10

# utilidades
python3 $S estado --formato texto
python3 $S ver 38247
python3 $S marcar-notificada 38247             # o --desmarcar
python3 $S pdf 38247 --indice 3 --forzar --paginas 0   # texto completo de un anexo
python3 $S hidratar 38247 --refrescar                  # releer una ficha ya guardada
```

| Opción | Para qué |
|---|---|
| `--dias N` | Ventana de publicación (`30` por defecto); `0` = sin límite |
| `--desde YYYY-MM-DD` | Fecha exacta de corte; tiene prioridad sobre `--dias` |
| `--estado NOMBRE` | Filtra el listado (`abierta`, `inicial`, `vacantes`…); repetible |
| `--sin-pdf` | No descarga el PDF (solo HTML) |
| `--max-paginas-pdf N` | Páginas por PDF al hidratar (`40` por defecto) |
| `--refrescar` | Vuelve a descargar aunque exista la ficha |

## Filtro final (lo aplica el agente)

### Geografía — solo provincia de Valencia

- **Válida** si el destino está en la provincia de Valencia.
- **Descartada** si el destino está fuera (Madrid, Barcelona, Sevilla,
  Alicante, Castellón…).
- **Dudosa** si no se concreta el destino o la convocatoria abarca varios
  centros y no queda claro. En una convocatoria multidestino, si un anexo
  incluye al menos un destino de la provincia de Valencia, cuenta como válida
  (anótalo en el motivo).
- La señal `senal_valencia` es solo eso, una señal: `valenciana` o
  «Comunidad Valenciana» también cubren Alicante y Castellón. Confirma la
  provincia leyendo el destino concreto.

### Grupo profesional

- **Válida:** Grupo B, Subgrupo C1, Técnico Superior, Titulado Superior de
  Actividades Técnicas y Profesionales, o equivalentes del Convenio Único /
  personal funcionario de escala C1/B (en el IV Convenio Único, `M3`).
- **Descartada:** plazas exclusivas de Doctorado, Licenciatura/Grado (A1/A2,
  `M1`/`M2`) o ESO/FP Medio (C2/E, `E1`/`E2`).
- **Excepción:** si la convocatoria incluye varias plazas y al menos una cumple
  el requisito, **no se descarta**; anota cuál cumple.
- **Dudosa** si el grupo no consta o el PDF no permite confirmarlo.

### Reglas de anotación

- `veredicto` admite `pendiente`, `valida`, `dudosa` y `descartada`.
- `--motivo` es obligatorio en `dudosa` y `descartada`.
- `--grupo` y `--ubicacion` son texto libre; escribe lo que consta, no lo que
  supongas.
- Un dato que no aparece se escribe `No consta`. Nunca se estima.

## Flujo de interacción

### Paso 0 — Comprobar el terreno

1. `listar --dias 30 --formato tabla`.
2. Si no hay convocatorias nuevas, informa y termina. No generes un informe
   vacío.

### Paso 1 — Hidratar

```bash
python3 $S hidratar --dias 30
```

- Una convocatoria ya hidratada **no se vuelve a pedir**. No uses
  `--refrescar` salvo que el usuario lo pida o que la ficha esté incompleta.
- Si `pdftotext` no está instalado, la ficha se guarda sin extracto: indícalo y
  usa los enlaces de la sección «Documentos».

### Paso 2 — Cualificar cada pendiente

```bash
python3 $S pendientes --formato json
```

Para cada una, en orden de encaje:

1. Lee `convocatorias/csic/fichas/<id>.md`.
2. Decide geografía y grupo con el filtro final de arriba.
3. Si necesitas un anexo (relación de destinos, titulaciones por plaza), pídelo:
   `python3 $S pdf <id> --indice N --forzar --paginas 0`.
4. Anota el veredicto:
   ```bash
   python3 $S veredicto <id> --estado valida|dudosa|descartada \
     --grupo "..." --ubicacion "..." --motivo "..."
   ```
5. No dejes ninguna pendiente del lote sin veredicto: si no puedes decidir, es
   `dudosa`, no `pendiente`.

### Paso 3 — Avisar por Telegram

Por cada convocatoria con veredicto **válida** o **dudosa** y `notificada: false`:

```bash
python3 $S notificar <id>
```

- Una sola vez por convocatoria; el índice evita duplicados.
- Las **descartadas no avisan**.
- Si el aviso falla (`ok:false`), sigue con el resto: queda sin notificar y se
  reintenta en la siguiente ejecución.
- En `--dry-run` o en pruebas usa `--sonda` (muestra el mensaje, no lo envía ni
  marca la convocatoria).
- El destino es el configurado en `SENSIBLE/telegram-postulacion.env` (hoy el
  grupo privado «Busqueda empleo»). Para un chat privado distinto, se cambia ese
  ID; nunca se escriben credenciales en el repositorio.

### Paso 4 — Informe

```bash
python3 $S informe
```

Escribe `convocatorias/csic/YYYYMMDD/csic-HHMM.md` con las válidas, dudosas,
descartadas y pendientes. Muestra la ruta y un resumen al usuario.

### Paso 5 — Cierre

Informa de: nuevas hidratadas, válidas, dudosas, descartadas, pendientes y si
Telegram quedó enviado o pendiente. Sin commits salvo petición expresa.

## Estructura de archivos

```
trabajo/
├── convocatorias/                    # ignorado por git (igual que ofertas/)
│   └── csic/
│       ├── index.json                # id → veredicto, notificada, fechas
│       ├── fichas/
│       │   └── 38247.md              # UNA ficha por convocatoria
│       ├── pdfs/
│       │   └── 38247-2.txt           # texto del PDF (solo si se descargó)
│       └── YYYYMMDD/
│           └── csic-HHMM.md          # informe de la ejecución
└── .opencode/skills/csic-convocatorias/
    ├── SKILL.md
    └── scripts/
        ├── convocatorias.py
        ├── buscar-csic-diario.sh
        └── centros-valencia.txt     # términos editables de la señal Valencia
```

## Reglas importantes

1. **No mezclar con `ofertas/`.** Las ofertas de empresas van por `job-search`;
   esto vive en `convocatorias/csic/`.
2. **Un archivo por convocatoria.** No vuelvas a descargar una ficha ya
   guardada; usa `--refrescar` solo con motivo.
3. **El script no decide.** Las señales (`senal_encaje`, `senal_grupos_*`,
   `senal_valencia`) ordenan la revisión; el veredicto lo escribe el agente.
4. **Solo Valencia provincia.** Ni Barcelona ni Madrid, aunque
   `sources/criterios-busqueda.md` los admita para ofertas de empresas: aquí la
   regla es la que dio el usuario.
5. **Grupo con excepción.** Varias plazas con al menos una B/C1/Técnico Superior
   no se descartan.
6. **Sin datos inventados.** Lo que no consta se escribe `No consta`.
7. **Avisos privados.** Telegram solo para válidas y dudosas nuevas; nunca
   credenciales en el mensaje ni en el repositorio.
8. **Ritmo y caché.** El script limita a 1 petición por segundo y respeta
   `robots.txt`. No pidas en bucle ni descargues todo el histórico sin filtro.
9. **Sin commits** sin que el usuario lo pida. `convocatorias/` está ignorado
   por git.

## Detalles de la fuente ya comprobados

No los vuelvas a descubrir a costa de una petición:

- El listado real está en `/convocatorias` (no en la portada del trámite) y
  pagina de 8 en 8 con `?page=N` (0-based).
- La vista filtrable es una **tabla** con: título, Tipo/Subtipo, Estado, Fecha de
  publicación, «Dirigido a» y plazo. La misma página trae además un bloque de
  «últimas» sin filtro: el script aísla solo la tabla (`view-display-id-page_`).
- Filtros GET comprobados: `title`, `field_subtipo_target_id`,
  `field_estado_target_id`, `field_fecha_publicacion_value` y `_1`.
- No hay endpoint JSON: `?_format=json` devuelve 406.
- La ficha de detalle es `/tramites/convocatorias-de-personal/convocatoria/<id>`
  y trae estado, tipo, subtipo, fecha, plazas, sistema, plazo, descripción,
  «dirigido a», contacto y documentos. **No** trae ubicación ni grupo como
  campos.
- Los PDF se descargan por
  `/tramites/convocatorias-de-personal/convocatoria/url-externa?url=...`, que
  redirige con ticket. La URL directa de `bambu.csic.es` da 401.
- El Anexo I de una convocatoria multidestino relaciona los contratos por
  comunidad autónoma (incluida «COMUNIDAD VALENCIANA»): es la fuente para
  confirmar si hay destinos en Valencia.
- `robots.txt` permite `/tramites` y `/convocatorias`; no hace falta login.

## Automatización

Lanzador: `.opencode/skills/csic-convocatorias/scripts/buscar-csic-diario.sh`
(`--dry-run` para un ensayo). Escribe el log en
`convocatorias/csic/YYYYMMDD/csic-HHMM.log` y avisa por Telegram del inicio y
del fin de la rutina.

La línea está instalada en la crontab del usuario (lunes y jueves a las 19:00):

```cron
0 19 * * 1,4 /home/elarreglador/Documentos/trabajo/.opencode/skills/csic-convocatorias/scripts/buscar-csic-diario.sh >> /home/elarreglador/Documentos/trabajo/convocatorias/csic/cron.log 2>&1
```
