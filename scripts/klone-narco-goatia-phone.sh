#!/usr/bin/env bash
# Narco Goatia / KLONE : Android Termux; all defaults offline.
set -euo pipefail
set +x

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$HOME/klone-next/.venv/bin/python"
ATLAS="$HOME/klone-var/narco-goatia"
MODE="${1:-status}"
if [ ! -x "$PY" ]; then
  echo "Puuttuu Termux Python: $PY"; exit 2
fi
cd "$ROOT"
echo "=== NARCO GOATIA / KLONE ==="
echo "Versio $(git rev-parse --short HEAD) | Data $ATLAS"
case "$MODE" in
  test)
    env -u OPENAI_API_KEY -u KLONE_COUNCIL72_API_APPROVAL \
        -u KLONE_COUNCIL72_DEBATE_APPROVAL \
        -u KLONE_NARCO_PUBLIC_INDEX_APPROVAL \
        PYTHONPATH="$ROOT/src" "$PY" -m unittest discover \
        -s tests -p 'test_narco_goatia*.py' -v
    ;;
  plan|status)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.narco_goatia_atlas \
      --root "$ATLAS" "$MODE"
    ;;
  search)
    QUERY="${2:-arkkityyppi}"
    PYTHONPATH="$ROOT/src" "$PY" -m klone.narco_goatia_atlas \
      --root "$ATLAS" search "$QUERY"
    ;;
  list)
    CATEGORY="${2:-substanssi}"
    PYTHONPATH="$ROOT/src" "$PY" -m klone.narco_goatia_atlas \
      --root "$ATLAS" list --kind "$CATEGORY" --limit 40
    ;;
  jung)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.narco_goatia_atlas \
      --root "$ATLAS" list --kind jung_kasite --limit 100
    ;;
  research)
    PYTHONPATH="$ROOT/src" "$PY" -m klone.narco_goatia_atlas \
      --root "$ATLAS" list --kind tutkimus --limit 100
    ;;
  council)
    RING="${2:-6}"
    QUERY="${3:-Arkkityyppien ja neurotieteen vertailu}"
    PYTHONPATH="$ROOT/src" "$PY" -m klone.narco_goatia_atlas \
      --root "$ATLAS" council "$RING" "$QUERY"
    ;;
  book)
    OUT="$ATLAS/narco-goatia-book-outline-$(date +%Y%m%d-%H%M%S)-$.md"
    mkdir -p "$ATLAS"
    PYTHONPATH="$ROOT/src" "$PY" -m klone.narco_goatia_book       --output "$OUT"
    echo "Sisällysluetteloluonnos: $OUT"
    ;;
  collect)
    # This is indexing, NOT full-text mirroring. Only PUBLIC metadata
    # from PsychonautWiki. Erowid has no crawler.
    SCOPE="${2:-substanssi}"
    REQUESTS="${3:-2}"
    case "$REQUESTS" in ''|*[!0-9]*)
      echo "Virheellinen pyyntömäärä"; exit 2;; esac
    if [ "$REQUESTS" -lt 1 ] || [ "$REQUESTS" -gt 8 ]; then
      echo "Kerralla vain 1–8 erillistä MediaWiki-pyyntöä"; exit 2
    fi
    if [ "${KLONE_NARCO_PUBLIC_INDEX_APPROVAL:-}" != \
         "HAE_VAIN_PSYCHONAUTWIKI_JULKISET_HAKEMISTOT" ]; then
      echo "Verkkokeräys estetty. Vaaditaan erillinen hyväksyntä:"
      echo "export KLONE_NARCO_PUBLIC_INDEX_APPROVAL=HAE_VAIN_PSYCHONAUTWIKI_JULKISET_HAKEMISTOT"
      exit 2
    fi
    echo "Vain julkisen PsychonautWikin luokitusnimikkeet; ei artikkeleiden tekstejä."
    echo "Ei Erowid-kokemustekstejä, ei henkilökohtaisia tietoja eikä GPT-kutsuja."
    PYTHONPATH="$ROOT/src" "$PY" -m klone.narco_goatia_atlas \
      --root "$ATLAS" collect --allow-network --scope "$SCOPE" \
      --requests "$REQUESTS" \
      --contact "${KLONE_NARCO_CONTACT:-https://github.com/SickDinner/klone}"
    ;;
  *)
    echo "Käyttö: bash scripts/klone-narco-goatia-phone.sh [test|plan|status|search|list|jung|research|council|book|collect]"
    exit 2
    ;;
esac
