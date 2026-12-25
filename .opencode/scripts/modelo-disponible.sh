#!/usr/bin/env bash
# Devuelve el nombre de un modelo de OpenCode que responde a un ping mínimo.
# Prueba primero el último modelo que funcionó y, si falla, recorre los modelos
# disponibles que coinciden con un patrón (por defecto, los gratuitos).
# Solo escribe el modelo elegido en stdout; los diagnósticos van a stderr.
set -euo pipefail

REPO="/home/elarreglador/Documentos/trabajo"
ESTADO="$REPO/SENSIBLE/modelo-ok.txt"
SEMILLA="opencode/subq-savant-1.4-free"
PATRON='^opencode/.*-free$'
TIMEOUT=30
MAX_INTENTOS=5
DIR_PRUEBA="/tmp/opencode"
LISTAR=0

uso() {
  cat <<'AYUDA'
Uso: modelo-disponible.sh [opciones]

Prueba con un ping mínimo el último modelo que funcionó y, si no responde,
los siguientes candidatos de `opencode models` hasta agotar los intentos.
Imprime únicamente el nombre del modelo válido en stdout y actualiza el
fichero de estado. Si ninguno responde, sale con código 1 sin alterar el estado.

Opciones:
  --estado RUTA       fichero con el último modelo válido (por defecto SENSIBLE/modelo-ok.txt)
  --patron REGEX      filtro de candidatos de `opencode models` (por defecto ^opencode/.*-free$)
  --timeout SEGUNDOS  límite de cada ping (por defecto 30)
  --max-intentos N    número máximo de modelos a probar, incluido el último válido (por defecto 5)
  --lista             muestra el estado y los candidatos sin hacer ping
  --ayuda, -h         muestra esta ayuda
AYUDA
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --estado) ESTADO="$2"; shift 2 ;;
    --patron) PATRON="$2"; shift 2 ;;
    --timeout) TIMEOUT="$2"; shift 2 ;;
    --max-intentos) MAX_INTENTOS="$2"; shift 2 ;;
    --lista) LISTAR=1; shift ;;
    --ayuda|-h) uso; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; uso >&2; exit 2 ;;
  esac
done

if [[ ! "$TIMEOUT" =~ ^[1-9][0-9]*$ || ! "$MAX_INTENTOS" =~ ^[1-9][0-9]*$ ]]; then
  echo "--timeout y --max-intentos deben ser enteros positivos" >&2
  exit 2
fi

# El estado es local de esta máquina: si aún no existe, se siembra con el
# último modelo conocido para que sea el primer candidato.
if [[ -f "$ESTADO" ]]; then
  ULTIMO="$(head -n 1 "$ESTADO" | tr -d '[:space:]')"
  [[ -n "$ULTIMO" ]] || ULTIMO="$SEMILLA"
else
  ULTIMO="$SEMILLA"
fi

CANDIDATOS=("$ULTIMO")
while IFS= read -r modelo; do
  [[ -n "$modelo" ]] || continue
  ya_visto=0
  for visto in "${CANDIDATOS[@]}"; do
    if [[ "$visto" == "$modelo" ]]; then ya_visto=1; break; fi
  done
  if [[ $ya_visto -eq 0 ]]; then CANDIDATOS+=("$modelo"); fi
done < <(opencode models | grep -E "$PATRON" || true)

if [[ $LISTAR -eq 1 ]]; then
  echo "Estado: $ULTIMO"
  echo "Candidatos (hasta $MAX_INTENTOS):"
  for i in "${!CANDIDATOS[@]}"; do
    if (( i >= MAX_INTENTOS )); then break; fi
    echo "  $((i + 1)). ${CANDIDATOS[$i]}"
  done
  exit 0
fi

mkdir -p "$(dirname "$ESTADO")" "$DIR_PRUEBA"

ping_modelo() {
  local modelo="$1" salida="" codigo=0
  salida="$(cd "$DIR_PRUEBA" && timeout "$TIMEOUT" opencode run --archived \
    --model "$modelo" --title "ping $modelo" \
    "Responde solo la palabra OK, sin usar herramientas ni modificar ficheros." 2>&1)" || codigo=$?

  if [[ $codigo -ne 0 ]]; then
    printf '  %s: sin respuesta (código %s, %ss)\n' "$modelo" "$codigo" "$TIMEOUT" >&2
    return 1
  fi
  if grep -qiE 'Model unavailable|Error:' <<<"$salida"; then
    printf '  %s: devolvió un error de modelo\n' "$modelo" >&2
    return 1
  fi
  if ! grep -qw 'OK' <<<"$salida"; then
    printf '  %s: respondió sin confirmar OK\n' "$modelo" >&2
    return 1
  fi
  printf '  %s: OK\n' "$modelo" >&2
  return 0
}

intentos=0
for modelo in "${CANDIDATOS[@]}"; do
  if (( intentos >= MAX_INTENTOS )); then break; fi
  intentos=$((intentos + 1))
  printf 'Ping %d/%d: %s\n' "$intentos" "$MAX_INTENTOS" "$modelo" >&2
  if ping_modelo "$modelo"; then
    temporal="$ESTADO.tmp.$$"
    printf '%s\n' "$modelo" > "$temporal"
    mv -f "$temporal" "$ESTADO"
    printf '%s\n' "$modelo"
    exit 0
  fi
done

echo "Ningún modelo respondió tras $intentos intentos" >&2
exit 1
