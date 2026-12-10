# SPEC 10 — Skill local: convocatorias de personal del CSIC

> **Estado:** Aprobado

> **Depende de:** 03-busca-ofertas-skill, 05-salidas-fuera-de-git, 09-notificaciones-telegram

> **Fecha:** 2026-12-10

> **Objetivo:** Automatizar la revisión de las convocatorias de personal de la sede electrónica del CSIC: hidratar una ficha por convocatoria, descartar las que queden fuera de la provincia de Valencia o no encajen en el grupo profesional B/C1/Técnico Superior, avisar por Telegram de cada válida o dudosa nueva y dejar un informe reproducible en `convocatorias/csic/`.

---

## Por qué existe esta especificación

El CSIC publica sus convocatorias en una sede Drupal sin API ni endpoint JSON. Revisarlas a mano obliga a entrar ficha por ficha, y la información que decide si merece la pena (destino y grupo profesional) no está en campos estructurados: vive en la descripción y en los PDF anexos.

Un script determinista puede recoger, descargar, parsear y deduplicar; no puede decidir con fiabilidad si «Técnicos Superiores Especializados» es A1 o C1, ni si un destino «Comunidad Valenciana» está en la provincia de Valencia. Ese juicio lo hace el agente con el texto delante. Esta skill formaliza esa división y guarda memoria para no releer lo mismo en cada ejecución.

---

## Alcance

**En:**

- **Nueva skill `.opencode/skills/csic-convocatorias/`** con `SKILL.md`, el script `convocatorias.py`, el lanzador `buscar-csic-diario.sh` y `centros-valencia.txt`.
- **Script `convocatorias.py`** con los subcomandos `listar`, `hidratar`, `pendientes`, `veredicto`, `notificar`, `pdf`, `informe`, `estado` y `ver`.
- **Un archivo por convocatoria** en `convocatorias/csic/fichas/<id>.md`; si existe, no se vuelve a descargar salvo `--refrescar`.
- **Índice** `convocatorias/csic/index.json` con veredicto, grupo, ubicación, motivo y estado de notificación.
- **Hidratación en dos capas**: HTML de la ficha siempre; texto del PDF de la convocatoria con extracto por palabras clave. Cualquier otro anexo se puede volcar bajo demanda con `pdf`.
- **Señales heurísticas** (no decisiones): menciones de Valencia, grupos compatibles/excluyentes, equivalencia del Convenio Único (`M1`–`M3`, `E1`–`E2`), plazas y encaje 0–100.
- **Aviso por Telegram** de cada convocatoria nueva con veredicto `valida` o `dudosa`, reutilizando `auto-apply/scripts/notificar_telegram.py` con un subcomando nuevo `convocatoria`.
- **Lanzador diario** con log y avisos de inicio/fin; la línea de cron se documenta y se instala en la crontab del usuario (lunes y jueves a las 19:00).
- **Árbol de datos propio** `convocatorias/`, ignorado por git, sin mezclarse con `ofertas/`.
- **Documentación:** esta spec, `SKILL.md`, `AGENTS.md`, `ESTRUCTURA.md` y `TODO.md`.

**Fuera del alcance:**

- Rellenar o presentar solicitudes en CONVOCA.
- Crear cuentas o usar el certificado del usuario.
- Buscar en el BOE u otros organismos; de momento solo CSIC.
- Descargar todos los anexos de todas las convocatorias: solo el de la convocatoria y, bajo demanda, los que pida el agente.
- Traducir las convocatorias.
- Sustituir el juicio del agente por una regla automática de grupo.

---

## Modelo de datos

### Ficha `convocatorias/csic/fichas/<id>.md`

Front-matter de una línea por campo (valores JSON, válidos como YAML):

| Campo | Contenido |
|---|---|
| `id`, `ref` | Identificador de la convocatoria |
| `titulo`, `url` | Título y enlace oficial |
| `fecha_publicacion`, `estado` | Datos de la ficha |
| `tipo`, `subtipo`, `plazas`, `sistema`, `plazo` | Datos de la ficha |
| `primera_vez`, `ultima_hidratacion` | Control de idempotencia |
| `veredicto`, `motivo`, `grupo`, `ubicacion` | Juicio del agente |
| `notificada` | Evita duplicar el aviso |
| `senal_*` | Señales heurísticas del script |

Cuerpo: descripción, «dirigido a», documentos numerados (para `pdf --indice`) y extracto del PDF con ventanas `[p. N]`.

### Índice `convocatorias/csic/index.json`

```json
{
  "version": 1,
  "actualizado": "2026-12-10T17:00:00+01:00",
  "convocatorias": {
    "38247": {
      "id": "38247", "titulo": "...", "url": "...", "ref": "38247",
      "fecha_publicacion": "2026-11-12", "estado": "Fase Inicial",
      "tipo": "Laboral", "subtipo": "Contratos en prácticas",
      "plazas": 250, "sistema": "Concurso", "plazo": "...",
      "documentos": [{"titulo": "...", "url": "...", "destino": "...", "pdf": true}],
      "senales": {"valencia": [], "grupos_compatibles": [], "grupos_excluyentes": [],
                  "solo_grupo_excluyente": true, "requiere_revision_grupo": true, "encaje": 15},
      "veredicto": "pendiente", "motivo": "", "grupo": "", "ubicacion": "",
      "notificada": false, "fecha_veredicto": null, "fecha_notificacion": null
    }
  }
}
```

### Mensaje de Telegram

```
📢 Nueva convocatoria CSIC válida
<línea 2: título>
<línea 3: tipo · subtipo · plazas>
<línea 4: grupo · ubicación>
<línea 5: motivo>          (solo dudosas)
<línea 6: publicada · plazo>
🔗 <url>
```

Las dudosas llevan cabecera `🟡 Convocatoria CSIC dudosa`. Las descartadas no avisan.

---

## Filtro final (regla del usuario)

- **Geografía:** solo provincia de Valencia. Fuera → descartada. Sin destino o multidestino sin concretar → dudosa, salvo que un anexo incluya al menos un destino de Valencia (válida).
- **Grupo:** válida con Grupo B, Subgrupo C1, Técnico Superior, Titulado Superior de Actividades Técnicas y Profesionales o equivalentes C1/B del Convenio Único (`M3`). Se descarta lo exclusivo de Doctorado, A1/A2 (`M1`/`M2`) o C2/E (`E1`/`E2`), **salvo** que haya varias plazas y al menos una cumpla.
- **Dudosa** cuando el dato no consta o el PDF no lo confirma. Nunca se deja pendiente un lote revisado.

---

## Plan de implementación

1. [x] Crear esta spec con estado `Aprobado`.
2. [x] Crear `.opencode/skills/csic-convocatorias/` con `scripts/`.
3. [x] Implementar `convocatorias.py`: listado paginado (tabla `page_`), hidratación de la ficha, descarga del PDF por la redirección con ticket y extracción con `pdftotext`.
4. [x] Persistencia idempotente: una ficha por ID, índice JSON atómico, caché de texto de PDF.
5. [x] Señales heurísticas de Valencia y grupo, con equivalencias del Convenio Único y encaje 0–100.
6. [x] Subcomandos de juicio y aviso: `pendientes`, `veredicto`, `notificar`, `marcar-notificada`, `informe`, `estado`, `ver`, `pdf`.
7. [x] Extender `notificar_telegram.py` con `convocatoria` (válida/dudosa) y con `--rutina`/`--resumen` en `lote`, manteniendo compatibilidad.
8. [x] Escribir `SKILL.md` con el flujo completo, las reglas y los detalles ya comprobados de la fuente.
9. [x] Crear `buscar-csic-diario.sh` y documentar e instalar la línea de cron (`0 19 * * 1,4`).
10. [x] Añadir `/convocatorias/` a `.gitignore` y actualizar `AGENTS.md`, `ESTRUCTURA.md` y `TODO.md`.
11. [x] Verificar: `py_compile`, `bash -n`, listado real, hidratación real con PDF, veredicto, informe, y avisos con `--sonda` (sin enviar).

---

## Criterios de aceptación

- [x] `python3 -m py_compile` de `convocatorias.py` y `notificar_telegram.py` sin errores; `bash -n buscar-csic-diario.sh` correcto.
- [x] `listar --dias 30` devuelve convocatorias reales con fecha (comprobado 2026-12-10: 6 en 30 días, 17 en 120).
- [x] `hidratar 38247` crea `fichas/38247.md`, `pdfs/38247-2.txt` y la entrada del índice; una segunda ejecución la omite.
- [x] El extracto del PDF incluye plazas, grupo `M2` y titulación, sin los pies de firma repetidos.
- [x] `veredicto` actualiza índice y ficha; `pendientes` deja de mostrarla.
- [x] `notificar --sonda` imprime el mensaje de válida y de dudosa sin abrir red ni marcar `notificada`.
- [x] `pdf 38247 --indice 3` descarga el Anexo I y encuentra la sección «COMUNIDAD VALENCIANA».
- [x] `informe` escribe `convocatorias/csic/YYYYMMDD/csic-HHMM.md`.
- [x] Ningún fichero del repositorio contiene credenciales; el destino de Telegram se lee en tiempo de ejecución.
- [x] `ofertas/` no se toca.

---

## Decisiones

- **Sí:** dos capas (script determinista + agente cualitativo), por la heterogeneidad de grupo y destino.
- **Sí:** un archivo por convocatoria y nunca releerlo sin `--refrescar`, para ahorrar peticiones y tokens.
- **Sí:** `convocatorias/` separado de `ofertas/`, como pidió el usuario.
- **Sí:** avisar por Telegram tanto de válidas como de dudosas; las descartadas no.
- **Sí:** PDF de la convocatoria siempre, y cualquier anexo bajo demanda.
- **Sí:** reutilizar el notificador existente en vez de duplicar la lógica de Telegram.
- **No:** decidir el grupo con una regla automática: se dan señales y decide el agente.
- **No:** mezclar estas convocatorias con las ofertas de empresas.

---

## Riesgos

| Riesgo | Mitigación |
|---|---|
| Cambia la maquetación del listado o de la ficha | Parser aislado por bloques y con fallback a enlaces; se puede revisar con una convocatoria real |
| El PDF no contiene el destino concreto | Señal de Valencia + lectura del Anexo I bajo demanda; si no se aclara, dudosa |
| Grupo ambiguo (p. ej. «Técnicos Superiores Especializados» de OPIs) | El agente lo confirma en el PDF; si no, dudosa |
| Se descarga el histórico completo | Ventana de 30 días por defecto y `--dias 0` explícito para todo |
| Adjuntos enormes (BOE) | Tope de páginas al hidratar y extracción por páginas bajo demanda |
| Telegram caído | `ok:false`, se sigue y se reintenta la siguiente pasada (no se marca notificada) |
| Credenciales filtradas | Se leen del entorno o de ficheros ignorados; nunca se escriben en el repo |
| Datos de terceros en git | `convocatorias/` está en `.gitignore` |

---

## Lo que **no** está en esta especificación

- Presentación de solicitudes o uso de certificado electrónico.
- Cuentas en la sede del CSIC.
- Búsqueda en otros organismos o en el BOE.
- Notificaciones de convocatorias descartadas.
- Versionar los datos de convocatorias.
