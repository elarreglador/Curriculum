#!/usr/bin/env bash
# Lanzador diario de la skill csic-convocatorias. No instala la línea de crontab.
set -euo pipefail

export HOME="/home/elarreglador"
export PATH="/home/elarreglador/.opencode/bin:/usr/local/bin:/usr/bin:/bin"

REPO="/home/elarreglador/Documentos/trabajo"
cd "$REPO"
SCRIPTS="$REPO/.opencode/skills/csic-convocatorias/scripts"
NOTIF="$REPO/.opencode/skills/auto-apply/scripts/notificar_telegram.py"
HELPER="$REPO/.opencode/scripts/modelo-disponible.sh"

FECHA="$(date +%Y%m%d)"
HORA="$(date +%H%M)"
mkdir -p "convocatorias/csic/$FECHA"
LOG="convocatorias/csic/$FECHA/csic-$HORA.log"

MODO="Ejecuta la skill csic-convocatorias: revisa las convocatorias de personal del CSIC de los últimos 30 días, hidrata las nuevas (ficha y PDF), descarta las que estén fuera de la provincia de Valencia y las exclusivas de Doctorado, A1/A2 o C2/E (salvo varias plazas con al menos una B/C1/Técnico Superior), marca como dudosas las que no concreten destino o grupo, avisa por Telegram de cada válida o dudosa nueva y genera el informe."
MODO_VALOR="normal"
if [[ "${1:-}" == "--dry-run" ]]; then
  MODO="Ejecuta la skill csic-convocatorias en modo --dry-run: hidrata y cualifica igual, pero no envíes avisos reales de Telegram (usa notificar --sonda) y no marques convocatorias como notificadas."
  MODO_VALOR="dry-run"
fi

INICIO_EPOCA="$(date +%s)"
INICIO_ISO="$(date --iso-8601=seconds)"
echo "$INICIO_ISO Inicio de la revisión de convocatorias CSIC" > "$LOG"

# Avisos best-effort: si Telegram falla, la rutina sigue. El JSON queda en el log.
python3 "$NOTIF" lote \
  --estado inicio --fecha "$INICIO_ISO" --modo "$MODO_VALOR" \
  --rutina "Convocatorias CSIC" --log "$LOG" \
  >> "$LOG" 2>&1 || true

# Sin -e durante la ejecución: aunque falle, se envía el aviso de fin con el código y la causa.
set +e
CAUSA=""
MODELO="${MODELO_CSIC:-}"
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
  opencode run --auto --archived --model "$MODELO" --title "convocatorias CSIC $FECHA" "$MODO" >> "$LOG" 2>&1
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
RESUMEN="$(python3 "$SCRIPTS/convocatorias.py" estado --formato texto 2>/dev/null || true)"

echo "$FIN_ISO Fin de la revisión de convocatorias CSIC (código $CODIGO)" >> "$LOG"

python3 "$NOTIF" lote \
  --estado fin --fecha "$FIN_ISO" --modo "$MODO_VALOR" \
  --rutina "Convocatorias CSIC" --duracion "$DURACION" --resumen "$RESUMEN" \
  --log "$LOG" --codigo "$CODIGO" --causa "$CAUSA" \
  >> "$LOG" 2>&1 || true

exit "$CODIGO"
