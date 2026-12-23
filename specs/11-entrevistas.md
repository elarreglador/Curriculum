# SPEC 11 — Skills locales: llamada inesperada y preparación de entrevista

> **Estado:** Aprobado

> **Depende de:** 02-cv-generator-skill, 03-busca-ofertas-skill, 05-salidas-fuera-de-git

> **Fecha:** 2026-12-23

> **Objetivo:** Preparar al usuario para una llamada inesperada de una empresa y para una entrevista con tiempo: dos skills encadenadas (`/llamada` y `/entrevista`) que localizan la candidatura aunque el nombre de la empresa se escriba mal, generan una tarjeta de supervivencia legible durante la llamada y, si hay tiempo, un dossier con banco de preguntas, todo en castellano y dentro de `output/YYYYMMDD-empresa/`.

---

## Por qué existe esta especificación

La cadena de búsqueda de empleo ya cubre buscar ofertas (`job-search`), preparar la candidatura (`cv-generator`) y enviarla (`auto-apply`). Lo que no cubre es el momento siguiente: una empresa llama.

Ese momento tiene dos velocidades muy distintas:

- **La llamada en curso:** el usuario teclea el prompt mientras suena el teléfono, con nervios y sin tiempo. Necesita una tarjeta corta, escaneable y sin preguntas de vuelta, y a menudo escribirá mal el nombre de la empresa.
- **La preparación previa:** hay una entrevista agendada y el usuario quiere un dossier completo, un banco de preguntas y respuestas redactadas con su experiencia real.

Forzarlas en una sola skill haría que la rápida fuera lenta y la profunda, superficial. Por eso son dos, con la primera encadenando a la segunda cuando aún hay margen para leer.

---

## Alcance

**En:**

- **Nueva skill `.opencode/skills/llamada/`** con `SKILL.md` y `scripts/buscar_empresa.py`.
- **Nueva skill `.opencode/skills/entrevista/`** con `SKILL.md`, que reutiliza el script de `llamada/scripts/`.
- **Script `buscar_empresa.py`**: búsqueda tolerante a errores de escritura, acentos, sufijos legales y nombres parciales sobre las fuentes locales.
- **Tarjeta de supervivencia** `output/YYYYMMDD-empresa/llamada-EMPRESA.md`, de 20–25 líneas, legible de reojo.
- **Dossier** `output/YYYYMMDD-empresa/entrevista-EMPRESA.md`, con dos modos: `llamada` (breve, encadenado) y `profundo` (completo, con banco de 30+ preguntas).
- **Apertura de VS Code** en el directorio de la candidatura (`code -n`) al generar la tarjeta, con el explorador visible y sin ficheros abiertos como pestaña, para consultar la oferta durante la llamada; el encadenado reutiliza la ventana (`code -r`) en vez de abrir otra.
- **Reutilización de `company-research`** en modo profundo para los datos estructurados de la empresa (identidad, perfil, finanzas), y de sus herramientas web para lo narrativo.
- **Documentación:** esta spec, ambos `SKILL.md`, `AGENTS.md`, `ESTRUCTURA.md` y `TODO.md`.

**Fuera del alcance:**

- Simulación interactiva de entrevista (el usuario decidió solo banco de preguntas escrito).
- Transcripción, voz o análisis de la llamada en tiempo real.
- Administración pública y convocatorias: eso es de `csic-convocatorias`, no se mezcla.
- Redactar correos de respuesta al entrevistador o negociaciones en nombre del usuario.
- Traducción: todo se redacta en castellano.
- Investigación web por defecto en `/llamada` (solo si el usuario concede tiempo extra).

---

## Modelo de datos

### Tarjeta `output/YYYYMMDD-empresa/llamada-EMPRESA.md`

Cabecera con los datos de localización y una sección por bloque, en este orden:

```markdown
# Llamada entrante — <Empresa>

**Buscado como:** «indar sistemas» · **Candidatura:** <ruta o «no registrada»> · **Confianza:** 87/100
**Fecha:** 2026-12-23 18:40 · **Puesto:** <título de la oferta o «No consta»>

## Quién llama
<Empresa en una frase: actividad, sede y tamaño si constan.>

## El puesto
<Una frase del puesto>. Encaja porque <razón en una línea>.

## 3 balas
- <Logro con cifra, listo para decir en voz alta.>
- ...
- ...

## 2 preguntas para hacerles
- ...
- ...

## Salario
Ancla: <dato de sources/datos-candidatura.md o «No consta»>.
Frase: «Prefiero no cerrar cifras ahora; ¿cuál es la banda del puesto?»

## Cierre
<Siguiente paso por escrito y despedida.>

## No hacer
- No comprometerse con cifras ni fechas en la llamada.
- No criticar a nadie ni inventar experiencia.
```

Reglas: máximo 25 líneas de contenido (sin contar títulos ni líneas en blanco); todo dato ausente se escribe `No consta`, nunca se estima.

### Dossier `output/YYYYMMDD-empresa/entrevista-EMPRESA.md`

- **Modo llamada** (el que encadena `/llamada`, tope 60 líneas): amplía la tarjeta con
  - «La empresa en 3 datos»,
  - «Preguntas probables» con respuesta corta de 1–2 líneas,
  - «Huecos y cómo justificarlos» (requisito de la oferta sin evidencia en el CV).
- **Modo profundo** (sin tope), con estas secciones:
  1. **Ficha de la empresa** (datos de `company-research` + notas web con fuentes).
  2. **El puesto**: requisitos de la oferta y el mapa requisito → evidencia del CV.
  3. **Huecos y riesgos**: qué no cubre el CV y cómo justificarlo sin inventar.
  4. **Banco de 30+ preguntas** clasificadas en RR. HH., técnicas, conductuales (formato STAR) y de caso; cada una con qué evalúan y un borrador de respuesta.
  5. **Preguntas para la empresa**.
  6. **Negociación salarial**: ancla de `sources/datos-candidatura.md` y estimación de mercado triangulada (ver abajo).
  7. **Fuentes**.

Los borradores de respuesta se apoyan **solo** en `sources/curriculum-base.md`, el CV de la candidatura y su `info.md`. Un logro o una cifra que no conste no se escribe: se marca `No consta` o se propone un tema sin cifra.

### Estimación salarial (solo dossier profundo)

La tarjeta no estima salario de mercado: muestra el ancla de `sources/datos-candidatura.md` y la pregunta al reclutador. La estimación se reserva al modo profundo, donde no hay prisa:

- Se triangula con al menos 2–3 fuentes públicas (Tecnoempleo, Glassdoor, Levels.fyi, guías de Michael Page/Hays/Spring) y, si existe, el rango publicado en la propia oferta.
- Cada cifra lleva fuente, URL y fecha de consulta; al final, un rango consolidado.
- Si no se consiguen dos fuentes, se escribe `No consta`: se prefiere un dato fiable y lento a uno rápido e inadecuado.
- No se mantiene una tabla local de bandas salariales: sin la tarjeta que la necesitaba, envejecería mal (YAGNI).

---

## Búsqueda tolerante de empresa (`buscar_empresa.py`)

```bash
S=.opencode/skills/llamada/scripts/buscar_empresa.py
python3 $S "indar sistemas"          # top 3 en texto
python3 $S "indra" --json           # salida estructurada para el agente
python3 $S "accenture" --raiz .     # raíz del proyecto explícita
```

**Fuentes locales:**

| Fuente | Qué se indexa |
|---|---|
| `output/*/` | nombre tras `YYYYMMDD-` en cada directorio de candidatura |
| `ofertas/*/lista-*.md`, `postulacion-*.md` | empresas mencionadas en los informes |
| `ofertas/envios.json` | campo empresa (y URL) de cada envío |
| `ofertas/empresas.json` | registro de `company-research`, si existe |

**Normalización:** minúsculas, sin acentos (NFD → ASCII), puntuación colapsada, sufijos societarios y genéricos eliminados (`s.l.`, `s.a.`, `s.a.u.`, `sl`, `sa`, `sau`, `inc`, `ltd`, `gmbh`, `corp`, `group`, `grupo`, `sistemas`, `soluciones`, `technologies`, `tecnologías`).

**Puntuación 0–100:** máximo entre la similitud de secuencia (`difflib.SequenceMatcher`) del nombre normalizado y la contención parcial (si el más corto aparece como tokens del más largo, proporción de longitud). No usa dependencias externas.

**Salida:** hasta 3 candidatos con nombre canónico, ruta del directorio de candidatura si existe, puntuación y motivo. Umbrales: ≥ 80 coincidencia clara; 60–79 dudosa (se usa y se anota en la tarjeta); < 60 sin coincidencia clara (tarjeta genérica de emergencia).

El script **nunca bloquea**: con coincidencia baja devuelve los mejores candidatos igualmente.

---

## Flujo encadenado

1. `/llamada "<empresa, aunque esté mal escrita>"` ejecuta el script y elige el mejor candidato.
2. Si hay directorio de candidatura, lee su `info.md`, CV y carta; si no, usa los informes de `ofertas/`.
3. Si no existe directorio, crea `output/YYYYMMDD-<slug>/` con la fecha del día y solo la tarjeta (sin foto ni CV), anotando «candidatura no registrada».
4. Escribe la tarjeta y la muestra en pantalla.
5. Abre VS Code en una ventana nueva sobre el directorio (`code -n "<directorio>"`), con el explorador visible y sin abrir ningún fichero como pestaña.
6. Carga automáticamente `/entrevista` en **modo llamada**, sin preguntar, para aprovechar el tiempo de lectura durante la llamada; al abrir sus documentos reutiliza la ventana con `code -r` en vez de crear otra.

Nota: VS Code no ofrece un indicador por línea de comandos para «sin pestañas». Si la instalación restaura pestañas de la sesión anterior, se cierran antes de la llamada; se documenta `window.restoreWindows: none` como ajuste opcional recomendado, pero la skill no lo modifica.

`/entrevista` invocada sola, sin argumentos, usa la empresa de la tarjeta más reciente del día; con `--modo llamada|profundo` (por defecto `profundo`). Si falta el puesto o la oferta en modo profundo, puede preguntar lo mínimo.

---

## Reglas de contenido

- Todo en **castellano**, incluidos los borradores de respuesta.
- Dato ausente → `No consta`; nunca se estima ni se inventa.
- Salario: en la tarjeta, solo el ancla de `sources/datos-candidatura.md`; en el dossier profundo, estimación triangulada con fuentes citadas.
- Solo empresas privadas.
- Sin credenciales ni datos sensibles en los documentos generados.

---

## Plan de implementación

1. [x] Crear esta spec.
2. [x] Crear `.opencode/skills/llamada/` y `.opencode/skills/entrevista/` con sus `scripts/`.
3. [x] Implementar `buscar_empresa.py` y probarlo con nombres reales mal escritos, con acentos y con sufijos legales.
4. [x] Escribir `llamada/SKILL.md`: tarjeta de 20–25 líneas, apertura de VS Code y encadenado a `/entrevista`.
5. [x] Escribir `entrevista/SKILL.md`: modos llamada y profundo, banco de preguntas, reutilización de `company-research` y de `buscar_empresa.py`.
6. [x] Implementar la apertura de VS Code (`code -n` en llamada, `code -r` en el encadenado); banderas `-n`/`-r` verificadas en `code --help`.
7. [x] Actualizar `AGENTS.md`, `ESTRUCTURA.md` y `TODO.md`.
8. [x] Verificar el flujo completo con datos reales: búsqueda tolerante y muestra de tarjeta y dossier de llamada en `/tmp/opencode/llamada-prueba/`.

---

## Criterios de aceptación

- [x] `python3 -m py_compile buscar_empresa.py` sin errores.
- [x] Un nombre mal escrito (`indar sistemas` → Indra Group, 80), otro con sufijo legal (`indra sistemas sa` → 100) y otro con acentos (`españa`) devuelven la empresa correcta en el top 3.
- [x] La tarjeta se genera en un solo paso, con todos sus bloques y ≤ 25 líneas de contenido (muestra de prueba: 14).
- [x] El encadenado produce `entrevista-EMPRESA.md` en modo llamada sin intervención (muestra: 23 líneas).
- [ ] El modo profundo incluye 30+ preguntas clasificadas y ninguna respuesta con datos inventados (pendiente de la primera ejecución real).
- [x] Todo el texto generado está en castellano y usa `No consta` cuando falta el dato.
- [x] La tarjeta no incluye rango salarial estimado: solo el ancla personal y la frase para preguntar.
- [ ] La sección salarial del dossier profundo cita al menos dos fuentes con URL y fecha, o escribe `No consta` (pendiente de la primera ejecución real).
- [x] No se escribe nada fuera de `output/`, salvo las skills y esta spec (las pruebas fueron a `/tmp/opencode`).
- [ ] Tras generar la tarjeta, VS Code queda abierto en el directorio de la candidatura con el explorador visible y sin ficheros abiertos como pestaña; el encadenado no abre una segunda ventana (pendiente de confirmar en escritorio; no se lanzó ninguna ventana durante la implementación).
- [x] Un nombre sin coincidencia (`zzzz qqqq`) devuelve los más parecidos con nivel `baja` sin error.

---

## Decisiones

- **Sí:** dos skills separadas por velocidad, encadenadas; una sola spec para el par.
- **Sí:** mismo directorio de salida que la candidatura (`output/YYYYMMDD-empresa/`).
- **Sí:** búsqueda tolerante con script determinista y puntuación, en vez de exigir el nombre exacto.
- **Sí:** todo en castellano.
- **Sí:** banco de preguntas escrito; **No:** simulación interactiva.
- **Sí:** solo empresas privadas; los avisos y convocatorias públicas quedan en `csic-convocatorias`.
- **Sí:** reutilizar `company-research` y su helper en modo profundo, y el script de `llamada` en `entrevista` (DRY).
- **Sí:** abrir VS Code en el directorio de la candidatura al generar la tarjeta (`code -n`) y reutilizar la ventana en el encadenado (`code -r`).
- **Sí:** estimación salarial solo en el dossier profundo, triangulada y citada; **No:** rango estimado en la tarjeta ni tabla local de bandas.

---

## Riesgos

| Riesgo | Mitigación |
|---|---|
| El nombre es muy genérico y hay varias empresas parecidas | Top 3 con puntuación; nunca bloquea y la tarjeta anota la duda |
| No hay candidatura registrada | Directorio mínimo del día + tarjeta genérica de emergencia |
| La empresa cambia de nombre comercial | Contención parcial y registro de `ofertas/empresas.json` |
| La tarjeta crece y deja de ser legible de reojo | Tope de líneas y bloques ordenados por prioridad |
| Respuestas con experiencia inventada | Solo se redactan desde CV, `info.md` y `sources/curriculum-base.md`; si falta, `No consta` |
| Se cruza con el flujo público del CSIC | Alcance restringido a empresas privadas y directorios separados |
| VS Code restaura pestañas de la sesión anterior | Se cierran antes de la llamada; `window.restoreWindows: none` documentado como ajuste opcional |
| La estimación salarial sale sesgada o poco fiable | Triangulación de 2–3 fuentes citadas con fecha; si no se consiguen, `No consta` |

---

## Lo que **no** está en esta especificación

- Simulación de entrevista con preguntas interactivas.
- Análisis de voz o de la llamada en tiempo real.
- Entrevistas de administración pública.
- Envío de correos o mensajes en nombre del usuario.
- Traducción de los documentos a otros idiomas.
