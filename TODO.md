# TODO

## Features

- [x] Fuente WeAreDevelopers en `ofertas.py` (enmienda spec 03): `--fuente wearedevelopers`, listado `/jobs.md?country=all&q=…` en Markdown y detalle por oferta en `<url>.md` (hidratado con `--detalle`, curl como fallback por el WAF de Cloudflare); la pasada se guarda en `wearedevelopers.json`.
- [x] Aviso por Telegram de cada oferta enviada (spec 09): helper `notificar_telegram.py` enganchado en el Paso 9 de `auto-apply`.
- [x] Destino propio de los avisos (enmienda de la spec 09): grupo «Busqueda empleo» configurado en `SENSIBLE/telegram-postulacion.env`, sin tocar el chat de las alertas de D-Lab.
- [x] Envío sin tope diario (enmienda de la spec 08): objetivo de al menos 15 candidaturas por ejecución, pisos de encaje 55/45/35/25, reserva en `job-search` y modo ampliado a puestos de técnico.
- [x] Filtros del formulario blandos (enmienda de la spec 08): experiencia, salario, permiso de trabajo, ubicación, seniority, disponibilidad e inglés dejan de descartar; se anotan solo en `envio-EMPRESA.md` y se envía el CV con los datos reales. `sin-responder` también pasa a ser blando (en blanco o neutro y envío).
- [x] Avisos de inicio y fin del lote (enmienda de la spec 09): subcomando `lote` de `notificar_telegram.py` enganchado en `postular-diario.sh`; el fin incluye duración, envíos registrados hoy, log y código de salida; en `--dry-run` ambos avisos van marcados como modo seco.
- [x] Convocatorias del CSIC (spec 10): skill `csic-convocatorias` con `convocatorias.py` (listado paginado, ficha por ID, extracto de PDF, señales de Valencia/grupo), árbol propio `convocatorias/` y aviso de Telegram para válidas y dudosas.
- [x] Programación de la búsqueda CSIC: línea `0 19 * * 1,4` instalada en la crontab del usuario (lunes y jueves a las 19:00), con log en `convocatorias/csic/cron.log`.
- [x] Preparación de entrevistas (spec 11): skills `llamada` y `entrevista`; búsqueda tolerante de empresa con `buscar_empresa.py`, tarjeta de supervivencia de 20-25 líneas, dossier con banco de preguntas y estimación salarial triangulada solo en modo profundo, y apertura de VS Code en el directorio de la candidatura.

## Fix

- [x] Helper `modelo-disponible.sh` sin modelos hardcodeados (2026-12-30): la cadena de candidatos se construye solo con el último modelo válido de `SENSIBLE/modelo-ok.txt` y los modelos de `opencode models` que cumplen el patrón; la firma de respuesta es el modelo disponible o `false`; al resolver (modelo o `false`) envía un aviso por Telegram (subcomando `modelo` de `notificar_telegram.py`) con el modelo o `false` y el llamador (detectado como el proceso padre); `postular-diario.sh` y `buscar-csic-diario.sh` leen la nueva firma.
- [x] Modelo retirado del cron (2026-12-25): `opencode/subq-savant-1.4-free` dejó de estar disponible el 24/12 y los cinco lanzamientos diarios fallaron en ~1 s con `Model unavailable` (0 CVs enviados). Helper reutilizable `.opencode/scripts/modelo-disponible.sh` (último modelo válido en `SENSIBLE/modelo-ok.txt` + hasta 5 gratuitos, ping de 30 s), integrado en `postular-diario.sh` y `buscar-csic-diario.sh`, con causa del fallo en el aviso de fin de Telegram.

## Tareas finalizadas

- [x] Verificación del aviso (2026-11-24): `--sonda`, fallo sin credenciales (salida 0) y mensaje de prueba real entregado (`message_id` 5034).
- [x] Verificación del nuevo destino (2026-11-24): ID `-5333087186` leído con `getUpdates?offset=-1` y mensaje de prueba enviado al grupo.
- [x] Verificación del envío sin tope (2026-11-25): 20 altas aceptadas por `registrar_envio.py`, duplicado por URL actualizado, `contar` informativo y sintaxis de los scripts revisada.
- [x] Verificación de los filtros blandos (2026-11-25): skill, spec 08, AGENTS.md, ESTRUCTURA.md y `datos-candidatura.md` alineados; plantillas de informe y registro actualizadas; estados de filtro conservados como legacy; sintaxis Python comprobada.
- [x] Verificación de los avisos de lote (2026-11-25): mensajes de inicio y fin probados con `--sonda` en modo normal y seco, con código de salida 7, y lanzador probado con `opencode run` sustituido por un stub; `py_compile` y `bash -n` correctos.
- [x] Rediseño del PDF del CV (2026-11-26): banda de cabecera azul pizarra con foto, iconos junto al nombre y contacto íntegro en la cabecera (con `elarreglador.eu` como enlace mediante `class="luz"`), sección final `Contacto` eliminada, secciones marcadas solo por una etiqueta gris sin título duplicado, nuevo bloque `INFORMACIÓN ADICIONAL` con vehículo propio, disponibilidad, ubicación y movilidad (dato del vehículo registrado en `datos-candidatura.md` y spec 08), dos proyectos destacados y enlaces web en cursiva (corchetes en el cuerpo, URL completa en la cabecera), plantilla condensada sin perder palabras clave ATS, 2 páginas verificadas con `pdftotext`/`pdfinfo`/`pdftoppm` y carta revisada.
- [x] Validación estructural del CV (2026-11-26): `generar_adjuntos.py` comprueba antes de convertir el `bgcolor`, las clases obligatorias y los assets; errores bloquean y advertencias se informan, sin validar nunca el texto redactable. Probado con la plantilla y con una copia rota.
- [x] Verificación de convocatorias CSIC (2026-12-10): listado real (6 en 30 días, 17 en 120), hidratación de la 38247 con PDF, extracto limpio, veredicto reflejado en ficha e índice, informe generado, notificaciones probadas con `--sonda` y Anexo I localizado en «COMUNIDAD VALENCIANA»; `py_compile` y `bash -n` correctos.
- [x] Provincia en el aviso de oferta (2026-12-25): `notificar_telegram.py oferta` acepta `--provincia` y muestra `Provincia: …` (opcional, se omite si no se da); SKILL.md, spec 09 y AGENTS.md actualizados.
