# Criterios de búsqueda de ofertas

Criterios **permanentes** de las búsquedas de empleo (skill `job-search`). Interno:
no se envía a las empresas ni forma parte del CV.

Se lee en el **Paso 1** de la skill, antes de derivar el resto de criterios de
`sources/curriculum-base.md`. Única fuente de la **banda de seniority** y de la
**geografía**.

## Banda de seniority

- **Admitida:** `junior`, `mid`.
- **Descartada:** `senior`, `lead`.

Motivo: 18 meses trabajando como desarrollador. Aunque el CV menciona más de
20 años en hardware, soporte y gestión de infraestructuras, eso no es
experiencia de desarrollo: un puesto senior no encaja.

## Geografía y modalidad

Base en **Valencia**. Solo cuenta el **tiempo ferroviario** desde Valencia hasta
la provincia: ni la distancia ni el coste del billete intervienen.

- **Corte:** **5 h por trayecto de ida** (10 h ida y vuelta). La red es radial,
  así que al medir un itinerario que pasa por Madrid se suman **2 h fijas de
  transbordo**.
- **Admitidas:** las provincias **limítrofes** (Castellón, Teruel, Cuenca,
  Albacete, Alicante) y las provincias **con AVE a Madrid** que no superen el
  corte de 5 h.
- **Por encima de 5 h:** solo ofertas **100 % remotas** de España o Europa.
- **Modalidad:** híbrido con **2-3 días de presencial como máximo** o **100 %
  teletrabajo**. El presencial completo se descarta.
- **Remoto:** sí, Europa.

Un tiempo no verificado se anota `No consta` y la provincia no recibe pasada
propia hasta comprobarlo: no se admite por estimación.

### Tiempos medidos

Fuente: GTFS de Renfe (`data.renfe.com`, «Horarios de alta velocidad, larga
distancia y media distancia»), día laborable **2026-12-22**, mejor itinerario
desde Valencia con 2 h de transbordo si pasa por Madrid.

| Nivel | Tiempo Valencia → provincia | Provincias (tiempo) | Bonus |
|---|---|---|---|
| N1 | ≤ 2 h | Castellón (0 h 43), Cuenca (0 h 54), Madrid (1 h 56) | +15 |
| N2 | 2 h – 3 h 30 | Albacete (2 h 01), Alicante (2 h 17), Ciudad Real (2 h 19), Tarragona (2 h 23), Teruel (2 h 27), Valladolid (3 h 06), Barcelona (3 h 09), Córdoba (3 h 22) | +5 |
| N3 | 3 h 30 – 5 h | Palencia (3 h 37), Burgos (3 h 47), Murcia (3 h 48), Girona (4 h 16), León (4 h 19), Sevilla (4 h 20), Segovia (4 h 31), Toledo (4 h 44) | 0 |
| N4 | > 5 h | resto | solo remoto |

Tokens:

- `--ubicacion` (N1): `valencia,castellon,castello,cuenca,madrid`
- `--ubicacion-media` (N2): `albacete,alicante,alacant,ciudad real,teruel,valladolid,barcelona,cordoba,tarragona`
- N3: sin bonus; se busca igual, con `--detalle 5`.
- Pasada remota (además, filtro duro): `spain,worldwide,europe,emea,...` según la consulta

## Revisión

- **Última revisión:** 2026-12-21.
- Cambie este fichero si cambia la banda, la geografía o la disposición a
  desplazarse; no hace falta tocar la skill.

## Descartes permanentes

Estos términos nunca se envían, independientemente del encaje. Se aplican
automáticamente en cada pasada de `pasadas-espana.sh` a través de
`ofertas.py --descartar`:

- `it`, `soporte tecnico`, `soporte de usuario`, `soporte informatico`,
  `help desk`, `helpdesk`, `mesa de servicio`, `service desk`,
  `tecnico informatico`, `tecnico de usuario`, `field technician`,
  `desktop support`, `it support`, `atencion al usuario`, `usuario final`,
  `mantenimiento informatico`, `mantenimiento de equipos`,
  `mantenimiento de ordenadores`, `reinstalacion`, `reinstalar windows`,
  `formateo`, `formatear`, `instalacion de windows`, `ampliacion de memoria`,
  `ampliar memoria`, `upgrade memoria`, `upgrade ram`, `servicio tecnico`

Motivo: son tareas de soporte de usuario final / IT operativo (ampliar memoria,
mantenimiento, reinstalación de Windows, etc.) que no encajan con el perfil del
candidato y no se desea realizar ese tipo de trabajo.
