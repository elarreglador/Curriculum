#!/usr/bin/env bash
# Lanza una pasada de búsqueda por CADA provincia admitida (niveles N1-N3 de
# sources/criterios-busqueda.md) para cada término indicado.
#
# Existe porque un agente puede "olvidar" provincias si solo se le da una lista
# en prosa: comprobado el 2026-12-22, la rutina buscó solo Valencia, Barcelona y
# Madrid. Con este script la cobertura es determinista.
#
# Uso:
#   pasadas-espana.sh --salida DIR --termino "IoT" [--termino "backend python"] \
#     --clave "iot,python" [--descartar "senior,lead"] [--minimo 55] [--dias 14] \
#     [--paginas 1] [--detalle 10] [--detalle-n3 5] [--sufijo reserva] [--ensayo]
#
# Las provincias y sus tokens de puntuación se mantienen aquí sincronizados con
# sources/criterios-busqueda.md: si cambia el reparto, cambie ambos.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
OFERTAS="$REPO/.opencode/skills/job-search/scripts/ofertas.py"

# Nivel -> provincias para --geo (texto que entiende LinkedIn).
N1=(Valencia Castellón Cuenca Madrid)
N2=(Albacete Alicante "Ciudad Real" Teruel Valladolid Barcelona Córdoba Tarragona)
N3=(Palencia Burgos Murcia Girona León Sevilla Segovia Toledo)

# Tokens de puntuación, en minúsculas y sin acentos (niveles 1 y 2).
UBICACION="valencia,castellon,castello,cuenca,madrid"
UBICACION_MEDIA="albacete,alicante,alacant,ciudad real,teruel,valladolid,barcelona,cordoba,tarragona"

SALIDA=""
SUFIJO=""
CLAVE=""
DESCARTAR=""
# Descartes permanentes definidos en sources/criterios-busqueda.md. Se aplican
# por defecto en cada pasada; se pueden sobreescribir pasando --descartar a este
# script.
DESCARTAR_POR_DEFECTO="it,soporte tecnico,soporte de usuario,soporte informatico,help desk,helpdesk,mesa de servicio,service desk,tecnico informatico,tecnico de usuario,field technician,desktop support,it support,atencion al usuario,usuario final,mantenimiento informatico,mantenimiento de equipos,mantenimiento de ordenadores,reinstalacion,reinstalar windows,formateo,formatear,instalacion de windows,ampliacion de memoria,ampliar memoria,upgrade memoria,upgrade ram,servicio tecnico"
MINIMO=55
DIAS=14
PAGINAS=1
DETALLE=10
DETALLE_N3=5
ENSAYO=0
TERMINOS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --salida) SALIDA="$2"; shift 2 ;;
    --termino) TERMINOS+=("$2"); shift 2 ;;
    --sufijo) SUFIJO="$2"; shift 2 ;;
    --clave) CLAVE="$2"; shift 2 ;;
    --descartar) DESCARTAR="$2"; shift 2 ;;
    --minimo) MINIMO="$2"; shift 2 ;;
    --dias) DIAS="$2"; shift 2 ;;
    --paginas) PAGINAS="$2"; shift 2 ;;
    --detalle) DETALLE="$2"; shift 2 ;;
    --detalle-n3) DETALLE_N3="$2"; shift 2 ;;
    --ensayo) ENSAYO=1; shift ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$SALIDA" || ${#TERMINOS[@]} -eq 0 ]]; then
  echo "Uso: $0 --salida DIR --termino T [--termino T2] [--clave CSV] [--descartar CSV] [--minimo N] [--sufijo S] [--ensayo]" >&2
  exit 2
fi

slug() {
  printf '%s' "$1" | iconv -f utf-8 -t ascii//TRANSLIT | tr '[:upper:]' '[:lower:]' \
    | tr -cs 'a-z0-9' '-' | sed 's/-$//'
}

[[ "$ENSAYO" -eq 0 ]] && mkdir -p "$SALIDA"

total=0
for grupo in N1 N2 N3; do
  eval "provincias=(\"\${${grupo}[@]}\")"
  detalle="$DETALLE"
  [[ "$grupo" == "N3" ]] && detalle="$DETALLE_N3"
  for provincia in "${provincias[@]}"; do
    for termino in "${TERMINOS[@]}"; do
      total=$((total + 1))
      fichero="$SALIDA/$(slug "$termino")-$(slug "$provincia")${SUFIJO:+-$SUFIJO}.json"
      if [[ "$ENSAYO" -eq 1 ]]; then
        echo "[ensayo] $termino @ $provincia ($grupo, detalle $detalle) -> $fichero"
        continue
      fi
      echo "[pasada] $termino @ $provincia ($grupo)"
      args=(buscar "$termino" --geo "$provincia, Spain" --dias "$DIAS" --paginas "$PAGINAS"
        --minimo "$MINIMO" --seniority "junior,mid"
        --ubicacion "$UBICACION" --ubicacion-media "$UBICACION_MEDIA"
        --detalle "$detalle" --formato json)
      [[ -n "$CLAVE" ]] && args+=(--clave "$CLAVE")
      DESCARTE="${DESCARTAR:-$DESCARTAR_POR_DEFECTO}"
      [[ -n "$DESCARTE" ]] && args+=(--descartar "$DESCARTE")
      python3 "$OFERTAS" "${args[@]}" > "$fichero" 2>> "$SALIDA/err.log" \
        || echo "[pasada] ERROR en $termino @ $provincia (ver $SALIDA/err.log)" >&2
    done
  done
done

echo "[pasadas-espana] $total pasadas$([[ "$ENSAYO" -eq 1 ]] && echo ' (ensayo)')"
