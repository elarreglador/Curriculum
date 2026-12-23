---
name: entrevista
description: Prepara un dossier de entrevista a partir de una candidatura registrada: ficha de la empresa, mapa requisito → evidencia del CV, huecos justificados, banco de 30+ preguntas con borradores de respuesta y estimación salarial triangulada con fuentes (solo en modo profundo). En modo llamada genera una versión breve encadenada desde la skill llamada.
---

# entrevista

Skill de preparación de entrevistas. Trabaja siempre sobre una candidatura de
`output/YYYYMMDD-empresa/` y escribe el dossier en ese mismo directorio, junto
al CV: `entrevista-EMPRESA.md`.

## Modos

| Modo | Cuándo | Salida |
|---|---|---|
| `llamada` | Encadenado desde `llamada`, durante la llamada | Breve, máximo 60 líneas, sin secciones largas |
| `profundo` | Preparación con tiempo (por defecto) | Dossier completo con banco de preguntas y salario |

## Flujo

1. **Localizar la empresa y la candidatura.** Reutiliza el script de
   `llamada` (DRY):

   ```bash
   S=.opencode/skills/llamada/scripts/buscar_empresa.py
   python3 $S "<empresa>"
   ```

   Con `--modo llamada` el directorio viene del encadenado: no vuelvas a
   buscarlo. Sin argumentos, usa la tarjeta `llamada-*.md` más reciente del día.
2. **Reunir fuentes.** `info.md`, CV y carta de la candidatura; la oferta y su
   enlace; `sources/curriculum-base.md`; y `sources/datos-candidatura.md` para
   cualquier dato personal. Nunca uses un dato que no esté en esas fuentes.
3. **Redactar según el modo** y guardar en `entrevista-EMPRESA.md`.
4. **Abrir en VS Code.** En modo llamada, reutiliza la ventana:
   `code -r "<directorio>"`. Invocada sola en modo profundo:
   `code -n "<directorio>"`. Sin abrir ficheros como pestaña salvo que el
   usuario lo pida.

## Modo llamada (tope 60 líneas)

Amplía la tarjeta en el mismo momento de la llamada, sin preguntar nada:

```markdown
# Entrevista exprés — <Empresa>

**Puesto:** <...> · **Candidatura:** <ruta>

## La empresa en 3 datos
- <Dato 1.>
- <Dato 2.>
- <Dato 3.>

## Preguntas probables
| Pregunta | Respuesta corta |
|---|---|
| <Pregunta> | <1-2 líneas, solo con experiencia real.> |

## Huecos y cómo justificarlos
- **<Requisito de la oferta>**: <no consta en el CV> → <cómo justificarlo sin inventar>.
```

Las respuestas cortas se apoyan solo en el CV y en `info.md`. Si un dato no
consta, se escribe `No consta`; no se rellena con suposiciones.

## Modo profundo (dossier completo)

Secciones, en este orden:

1. **Ficha de la empresa.** Datos estructurados con `company-research`
   (identidad, perfil, finanzas) y lo narrativo con las herramientas web,
   citando fuente y fecha:

   ```bash
   C=.opencode/skills/company-research/scripts/company_research.py
   python3 $C "<empresa>" --format json
   ```

2. **El puesto.** Requisitos de la oferta y el mapa requisito → evidencia del
   CV (qué cubre y con qué, qué no).
3. **Huecos y riesgos.** Qué no cubre el CV y cómo justificarlo sin inventar.
4. **Banco de 30+ preguntas.** Clasificadas; cada una con *qué evalúan* y un
   borrador de respuesta:
   - 8 de RR. HH. (motivación, salario, disponibilidad, por qué esta empresa).
   - 10 técnicas (lenguajes, IoT, embebido, Linux, redes, cloud, seguridad).
   - 8 conductuales en formato STAR.
   - 4 de caso o de diseño.
5. **Preguntas para la empresa.**
6. **Negociación salarial** (ver abajo).
7. **Fuentes.**

## Estimación salarial (solo modo profundo)

La tarjeta de `llamada` no estima: solo lleva el ancla personal y la pregunta al
reclutador. Aquí sí, con tiempo y sin prisa por un dato rápido e inadecuado:

- **Fuentes admitidas**: el rango publicado en la propia oferta; Tecnoempleo;
  Glassdoor; Levels.fyi; guías salariales de Michael Page, Hays o Spring.
- **Triangula al menos 2–3 fuentes** y cita cada cifra con fuente, URL y fecha
  de consulta.
- Cierra con un **rango consolidado** y un aviso de que es orientativo.
- Si no se consiguen dos fuentes, escribe `No consta`. Nunca estimes «a ojo».
- El ancla personal sale de `sources/datos-candidatura.md` y va en línea aparte.

## Reglas

- Todo en castellano, incluidos los borradores de respuesta.
- Dato ausente → `No consta`; jamás se inventa un logro, una cifra o una fuente.
- Solo empresas privadas; las convocatorias públicas son de `csic-convocatorias`.
- No se escribe nada fuera de `output/`.
