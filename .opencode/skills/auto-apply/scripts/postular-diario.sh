#!/usr/bin/env bash
# Lanzador diario de la skill auto-apply. No instala la línea de crontab.
set -euo pipefail

export HOME="/home/elarreglador"
export PATH="/home/elarreglador/.opencode/bin:/usr/local/bin:/usr/bin:/bin"

# cron no hereda la sesión gráfica: derivar el entorno para el navegador headed.
export DISPLAY="${DISPLAY:-:0}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
if [[ -z "${XAUTHORITY:-}" ]]; then
  XAUTHORITY="$(ls -1t "$XDG_RUNTIME_DIR"/.mutter-Xwaylandauth.* 2>/dev/null | head -1 || true)"
  [[ -z "$XAUTHORITY" && -r "$HOME/.Xauthority" ]] && XAUTHORITY="$HOME/.Xauthority"
  [[ -n "$XAUTHORITY" ]] && export XAUTHORITY
fi

REPO="/home/elarreglador/Documentos/trabajo"
cd "$REPO"
SCRIPTS="$REPO/.opencode/skills/auto-apply/scripts"
HELPER="$REPO/.opencode/scripts/modelo-disponible.sh"

FECHA="$(date +%Y%m%d)"
HORA="$(date +%H%M)"
mkdir -p "ofertas/$FECHA"
LOG="ofertas/$FECHA/postulacion-$HORA.log"

# Cierra procesos Playwright MCP colgados y libera el LOCK del perfil si no hay
# procesos activos usando el navegador. Evita que ejecuciones previas dejen el
# perfil bloqueado y la siguiente sesión no disponga de herramientas MCP.
cerrar_procesos_mcp() {
  local perfil_lock="$REPO/SENSIBLE/playwright-profile/LOCK"

  if pgrep -f "playwright-mcp" >/dev/null 2>&1; then
    pkill -f "playwright-mcp" 2>/dev/null || true
    sleep 3
    if pgrep -f "playwright-mcp" >/dev/null 2>&1; then
      pkill -9 -f "playwright-mcp" 2>/dev/null || true
      sleep 2
    fi
  fi

  if [[ -f "$perfil_lock" ]] && ! pgrep -f "playwright-mcp" >/dev/null 2>&1; then
    rm -f "$perfil_lock"
    echo "$(date --iso-8601=seconds) LOCK huérfano del perfil MCP eliminado" >> "$LOG"
  fi
}

# Limpieza previa: cerrar procesos MCP colgados antes de iniciar la ejecución.
cerrar_procesos_mcp >> "$LOG" 2>&1 || true

MODO="Ejecuta la skill auto-apply: haz SIEMPRE una búsqueda nueva en esta pasada con job-search (una pasada por cada provincia admitida N1-N3, más la fuente WeAreDevelopers (country=all, guardada en wearedevelopers.json), la remota y la reserva de encaje ≥ 25, en un directorio pasadas-HHMM propio; no reutilices informes ni JSON de ejecuciones anteriores del mismo día) y company-jobs, sin ampliar modalidad ni geografía. Si un portal exige login, usa account-signup para iniciar sesión con la cuenta existente en SENSIBLE/cuentas.json o la sesión activa antes de dar la oferta por bloqueada. Prioriza las mejores ofertas y baja el umbral por pasadas (55/45/35/25) hasta enviar al menos 15 candidaturas; si faltan, lanza rondas ampliadas nuevas a empleos de informática afines, incluidos los de técnico. No hay tope diario: sigue hasta agotar la cola y envía las candidaturas que superen los filtros del formulario."
MODO_VALOR="normal"
if [[ "${1:-}" == "--dry-run" ]]; then
  MODO="Ejecuta la skill auto-apply en modo --dry-run: recorre el flujo sin pulsar Enviar, sin crear cuentas ni abrir el correo, y registra cada oferta."
  MODO_VALOR="dry-run"
fi

INICIO_EPOCA="$(date +%s)"
INICIO_ISO="$(date --iso-8601=seconds)"
echo "$INICIO_ISO Inicio de la postulación diaria" > "$LOG"

# Avisos best-effort: si Telegram falla, el lote sigue. El JSON queda en el log.
python3 "$SCRIPTS/notificar_telegram.py" lote \
  --estado inicio --fecha "$INICIO_ISO" --modo "$MODO_VALOR" --log "$LOG" \
  >> "$LOG" 2>&1 || true

# Sin -e durante la ejecución: aunque falle, se envía el aviso de fin con el código y la causa.
set +e
CAUSA=""
MODELO="${MODELO_POSTULACION:-}"
if [[ -z "$MODELO" ]]; then
  SALIDA="$("$HELPER" 2>>"$LOG")"
  if [[ "$SALIDA" == "false" || -z "$SALIDA" ]]; then
    CAUSA="ningún modelo de OpenCode respondió al ping"
  else
    MODELO="$SALIDA"
  fi
fi

if [[ -n "$MODELO" ]]; then
  echo "$INICIO_ISO Modelo seleccionado: $MODELO" >> "$LOG"
  opencode run --auto --archived --model "$MODELO" --title "postulación diaria $FECHA" "$MODO" >> "$LOG" 2>&1
  CODIGO=$?
  if [[ $CODIGO -ne 0 ]]; then
    CAUSA="opencode run terminó con código $CODIGO (ver log)"
  fi
else
  echo "$INICIO_ISO $CAUSA" >> "$LOG"
  CODIGO=1
fi
set -e

FIN_ISO="$(date --iso-8601=seconds)"
DURACION=$(( $(date +%s) - INICIO_EPOCA ))
ENVIADAS="$(python3 "$SCRIPTS/registrar_envio.py" contar 2>/dev/null \
  | python3 -c 'import json,sys; print(json.load(sys.stdin).get("enviadas_hoy", ""))' 2>/dev/null || true)"

echo "$FIN_ISO Fin de la postulación diaria (código $CODIGO)" >> "$LOG"

python3 "$SCRIPTS/notificar_telegram.py" lote \
  --estado fin --fecha "$FIN_ISO" --modo "$MODO_VALOR" \
  --duracion "$DURACION" --enviadas "$ENVIADAS" --log "$LOG" --codigo "$CODIGO" \
  --causa "$CAUSA" >> "$LOG" 2>&1 || true

# Limpieza posterior: cerrar procesos MCP tras finalizar la postulación para no
# dejar el perfil bloqueado en la siguiente ejecución.
cerrar_procesos_mcp >> "$LOG" 2>&1 || true
