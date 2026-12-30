#!/usr/bin/env bash
# Helper de modelos de OpenCode.
#
# Firma de la respuesta (modo normal): stdout contiene únicamente el nombre
# del modelo disponible (p. ej. "opencode/iceman-free") o la palabra "false"
# si ninguno respondió. Los diagnósticos van a stderr.
#
# Al resolver (modelo encontrado o no), envía un aviso por Telegram con el
# modelo o "false" y el nombre del script que lo llamó (detectado
# automáticamente como el proceso padre).
set -euo pipefail

REPO="/home/elarreglador/Documentos/trabajo"
ESTADO="$REPO/SENSIBLE/modelo-ok.txt"
PATRON='^opencode/.*-free$'
TIMEOUT=30
MAX_INTENTOS=5
DIR_PRUEBA="/tmp/opencode"
LISTAR=0
NOTIF="$REPO/.opencode/skills/auto-apply/scripts/notificar_telegram.py"

uso() {
  cat <<'AYUDA'
Uso: modelo-disponible.sh [opciones]

Prueba con un ping mínimo el último modelo que funcionó y, si falla, los
siguientes candidatos (modelos de `opencode models` que cumplen el patrón)
hasta agotar los intentos. Imprime en stdout únicamente el nombre del modelo
válido o la palabra "false". Los diagnósticos van a stderr.

Opciones:
  --estado RUTA       fichero con el último modelo válido (por defecto SENSIBLE/modelo-ok.txt)
  --patron REGEX      filtro de candidatos de `opencode models` (por defecto ^opencode/.*-free$)
  --timeout SEGUNDOS  límite de cada ping (por defecto 30)
  --max-intentos N    número máximo de modelos a probar (por defecto 5)
  --lista             muestra el estado y los candidatos sin hacer ping ni aviso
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

# Detectar el llamador: el proceso padre (la shell que ejecutó este script).
detectar_llamado() {
  local linea candidato
  linea="$(ps -o args= -p "$PPID" 2>/dev/null | tail -n 1)" || return 0
  candidato="${linea##* }"
  if [[ "$candidato" == */* ]]; then
    candidato="${candidato##*/}"
  fi
  printf '%s\n' "$candidato"
}
LLAMADO="$(detectar_llamado)"
[[ -n "$LLAMADO" ]] || LLAMADO="desconocido"

# El estado es local de esta máquina: si aún no existe, no hay modelo
# semilla; los candidatos son los de `opencode models`.
ULTIMO=""
if [[ -f "$ESTADO" ]]; then
  ULTIMO="$(head -n 1 "$ESTADO" | tr -d '[:space:]')"
fi

# Candidatos: primero el último modelo válido, luego los modelos de
# `opencode models` que cumplan el patrón, sin duplicados.
CANDIDATOS=()
if [[ -n "$ULTIMO" ]]; then
  CANDIDATOS+=("$ULTIMO")
fi
while IFS= read -r modelo; do
  [[ -n "$modelo" ]] || continue
  ya_visto=0
  for visto in "${CANDIDATOS[@]}"; do
    if [[ "$visto" == "$modelo" ]]; then ya_visto=1; break; fi
  done
  if [[ $ya_visto -eq 0 ]]; then CANDIDATOS+=("$modelo"); fi
done < <(opencode models | grep -E "$PATRON" || true)

if [[ $LISTAR -eq 1 ]]; then
  echo "Estado: ${ULTIMO:-<ninguno>}"
  echo "Candidatos (hasta $MAX_INTENTOS):"
  for i in "${!CANDIDATOS[@]}"; do
    if (( i >= MAX_INTENTOS )); then break; fi
    echo "  $((i + 1)). ${CANDIDATOS[$i]}"
  done
  exit 0
fi

mkdir -p "$(dirname "$ESTADO")" "$DIR_PRUEBA"

# Envía el aviso por Telegram (best-effort: nunca impide el resultado).
enviar_aviso() {
  local modelo="$1"
  local fecha
  fecha="$(date --iso-8601=seconds)"
  python3 "$NOTIF" modelo \
    --modelo "$modelo" \
    --llamado-por "$LLAMADO" \
    --fecha "$fecha" >/dev/null 2>&1 || true
}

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
    enviar_aviso "$modelo"
    printf '%s\n' "$modelo"
    exit 0
  fi
done

enviar_aviso "false"
echo "Ningún modelo respondió tras $intentos intentos" >&2
printf 'false\n'
exit 1
