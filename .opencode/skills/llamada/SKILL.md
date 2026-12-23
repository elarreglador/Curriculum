---
name: llamada
description: Prepara en segundos la tarjeta de supervivencia para una llamada inesperada de una empresa, con búsqueda tolerante a nombres mal escritos, la abre en VS Code y encadena la preparación de la entrevista. Úsala cuando el usuario diga que le está llamando o le ha llamado una empresa sin aviso.
---

# llamada

Skill de emergencia para una llamada entrante. El usuario escribe el prompt
mientras suena el teléfono: no hay tiempo para preguntas, ni para investigar
en red, ni para documentos largos. La salida es una tarjeta que se lee de reojo
mientras habla la otra persona.

## Principio de diseño

Todo lo que se pueda resolver con ficheros locales, se resuelve; lo que exija
red, se delega al dossier de `entrevista`. La tarjeta nunca estima salario de
mercado: solo muestra el ancla personal y la pregunta que hay que hacerle al
reclutador. Una cifra inventada o poco fiable en plena llamada ancla peor que
no dar ninguna.

## Flujo

1. **Buscar la empresa** con el script, tal cual lo escriba el usuario (con
   erratas, acentos o sufijos incluidos):

   ```bash
   S=.opencode/skills/llamada/scripts/buscar_empresa.py
   python3 $S "<nombre tal cual>"
   python3 $S "<nombre tal cual>" --json   # si necesitas el detalle
   ```

2. **Elegir candidato.** Usa el primero: con nivel `clara` o `dudosa`, es la
   empresa; con nivel `baja`, escribe la tarjeta genérica de emergencia y anota
   la duda en la cabecera. Nunca te quedes esperando una confirmación.
3. **Localizar la candidatura.** Si el candidato trae `directorio`, usa ese
   (es el más reciente que existe). Si no existe ninguno, crea
   `output/YYYYMMDD-<slug>/` con la fecha del día y el nombre en minúsculas,
   sin acentos y con guiones. La tarjeta es el único fichero.
4. **Leer solo lo necesario.** Del directorio: `info.md` (empresa, puesto,
   oferta), el CV `curriculum-*.md` y la carta `carta-*.md` si existen. Si no
   hay directorio, lee las fuentes de `ofertas/` que devolvió el script (puesto,
   enlace y descripción). No abras más ficheros de los necesarios.
5. **Escribir la tarjeta** en `output/YYYYMMDD-empresa/llamada-EMPRESA.md`
   (nombre del fichero en mayúsculas, sin acentos) y mostrarla en pantalla.
6. **Abrir VS Code** en el directorio, sin ficheros abiertos como pestaña:

   ```bash
   code -n "<directorio>"   # ventana nueva
   ```

   Si `code` no está disponible, dilo en una línea y sigue. Si la ventana
   restaura pestañas de la sesión anterior, ciérralas antes de continuar (la
   skill no toca la configuración de VS Code).
7. **Encadenar `entrevista`**: carga la skill `entrevista` en **modo llamada**
   con el mismo directorio y empresa, sin preguntar. Allí se abre el documento
   con `code -r "<directorio>"` para reutilizar la ventana.

## Tarjeta (plantilla)

Máximo 25 líneas de contenido, sin contar títulos ni líneas en blanco.

```markdown
# Llamada entrante — <Empresa>

**Buscado como:** «<lo que escribió el usuario>» · **Candidatura:** <ruta o «no registrada»> · **Confianza:** <NN>/100
**Fecha:** <YYYY-MM-DD HH:MM> · **Puesto:** <título de la oferta o «No consta»>

## Quién llama
<Empresa en una frase: actividad, sede y tamaño si constan.>

## El puesto
<Una frase del puesto>. Encaja porque <razón en una línea>.

## 3 balas
- <Logro del CV con cifra, relevante para la oferta.>
- <...>
- <...>

## 2 preguntas para hacerles
- <Pregunta sobre el puesto o el equipo.>
- <Pregunta sobre el proceso o el siguiente paso.>

## Salario
Ancla: <salario pretendido de sources/datos-candidatura.md o «No consta»>.
Frase: «Prefiero no cerrar cifras ahora; ¿cuál es la banda del puesto?»

## Cierre
<Siguiente paso por escrito y despedida.>

## No hacer
- No comprometer cifras ni fechas en la llamada.
- No criticar a nadie ni inventar experiencia.
```

## Tarjeta genérica de emergencia

Si no hay candidato útil (nivel `baja`) o falta casi todo:

- Cabecera con la consulta y `Candidatura: no registrada`.
- «Quién llama», «El puesto» y «3 balas» con lo poco que haya, cada dato
  ausente como `No consta`.
- Las 2 preguntas, el bloque de salario, el cierre y el «No hacer» se mantienen:
  son los que salvan la llamada.

## Reglas

- Todo en castellano; los datos ausentes se escriben `No consta`, nunca se
  estiman.
- Nada de preguntas de vuelta ni de investigación web por defecto.
- Solo empresas privadas: las convocatorias públicas son de
  `csic-convocatorias`.
- No se escribe nada fuera de `output/`.
