#!/usr/bin/env bash
# KLONE / Kultakantiset. Offline-only Termux owner-owned library.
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
echo "=== KLONE / KULTAKANTISET (EI VIRTUAALIHAHMOJA) ==="
echo "Versio $(git rev-parse --short HEAD) | Data $GOLD"
case "$MODE" in
  test)
    env -u OPENAI_API_KEY -u KLONE_COUNCIL72_CONFIRM_PUBLIC \
      PYTHONPATH="$ROOT/src" "$PY" -m unittest discover \
      -s tests -p 'test_golden_library*.py' -v
    ;;
  init|status)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library \
      --root "$GOLD" status
    ;;
  plan|catalog|connections|research)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library \
      --root "$GOLD" "$MODE"
    ;;
  search)
    QUERY="${2:-PiHKAL}"
    PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library \
      --root "$GOLD" search "$QUERY"
    ;;
  health)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library_maintenance \
      --root "$GOLD" health
    ;;
  export|verify)
    shift
    if [ "$MODE" = "export" ]; then
      # An explicit output path and --owner-confirmed are required.
      PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library_maintenance \
        --root "$GOLD" export "$@"
    else
      PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library_maintenance \
        --root "$GOLD" verify "$@"
    fi
    ;;
  add|remove|revise)
    shift
    # Owner must explicitly provide --owner-confirmed to edit Gold selection.
    PYTHONPATH="$ROOT/src" "$PY" -m klone.golden_library \
      --root "$GOLD" "$MODE" "$@"
    ;;
  *)
    echo "Käyttö: bash scripts/klone-golden-library-phone.sh [test|init|status|plan|catalog|connections|research|search|health|export|verify|add|remove|revise]"
    exit 2
    ;;
esac
