#!/usr/bin/env bash
# KLONE Kultakantiset / Satukomitea (Termux). No network by default.
set -euo pipefail
set +x
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$HOME/klone-next/.venv/bin/python"
GOLD="$HOME/klone-var/golden-library"
MODE="${1:-status}"
if [ ! -x "$PY" ]; then
  echo "Puuttuu Termux Python: $PY"; exit 2
fi
cd "$ROOT"
echo "=== KLONE KULTAKANTISET + VARJOKERROS ==="
echo "Versio $(git rev-parse --short HEAD) | Data $GOLD"
case "$MODE" in
  test)
    env -u OPENAI_API_KEY -u KLONE_COUNCIL72_CONFIRM_PUBLIC \
      PYTHONPATH="$ROOT/src" "$PY" -m unittest discover \
      -s tests -p 'test_golden_shadow*.py' -v
    ;;
  init|status)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library \
      --root "$GOLD" status
    ;;
  catalog|connections|plan)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library \
      --root "$GOLD" "$MODE"
    ;;
  cast)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.shadow_home cast
    ;;
  scene)
    EVENT="${2:-quiet}"
    TICK="${3:-0}"
    TOPIC="${4:-}"
    PYTHONPATH="$ROOT/src" "$PY" -m klone.shadow_home \
      scene --event "$EVENT" --tick "$TICK" --topic "$TOPIC"
    ;;
  add|remove)
    shift
    # Owner must explicitly pass --owner-confirmed in the arguments.
    PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library \
      --root "$GOLD" "$MODE" "$@"
    ;;
  *)
    echo "Käyttö: bash scripts/klone-golden-shadow-phone.sh [test|init|status|plan|catalog|connections|cast|scene|add|remove]"
    exit 2
    ;;
esac
