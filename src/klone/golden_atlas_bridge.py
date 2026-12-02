"""KLONE Gold Books × Knowledge Atlas: strictly read-only source references.

No browser network, no Wikipedia ingestion, no creation of Atlas tables, no
fulltext copying. Curated motif-to-article *titles* are hypotheses, and every
match is to an actually indexed local page revision, not scientific truth.
"""
from __future__ import annotations

from pathlib import Path
import sqlite3
from urllib.parse import quote

from .golden_library import GoldenLibrary, GoldenError

KIND = "klone-golden-knowledge-atlas-links-v1"
DEFAULT_ATLAS_ROOT = Path.home() / "klone-var/knowledge-atlas"

# Source lookup hints, NOT claims that the owner-selected work contains these
# statements, agrees with these articles or has read them.
CURATED_TITLE_HINTS = {
    "tietoisuus": (("fi", "Tietoisuus"), ("en", "Consciousness")),
    "psykofarmakologian-historia": (
        ("fi", "Psykofarmakologia"), ("en", "Psychopharmacology")),
    "kokemustutkimus": (
        ("fi", "Fenomenologia"), ("en", "Phenomenology")),
    "tutkimusetiikka": (
        ("fi", "Tutkimusetiikka"), ("en", "Research ethics")),
    "kulttuurihistoria": (
        ("fi", "Kulttuurihistoria"), ("en", "Cultural history")),
    "monitieteisyys": (
        ("fi", "Tieteidenvälisyys"), ("en", "Interdisciplinarity")),
    "symbolit": (("fi", "Symboli"), ("en", "Symbol")),
    "historia": (("fi", "Historia"), ("en", "History")),
    "taide": (("fi", "Taide"), ("en", "Art")),
    "luovuus": (("fi", "Luovuus"), ("en", "Creativity")),
    "muisti": (("fi", "Muisti"), ("en", "Memory")),
    "neurotiede": (("fi", "Neurotiede"), ("en", "Neuroscience")),
    "filosofia": (("fi", "Filosofia"), ("en", "Philosophy")),
    "matematiikka": (("fi", "Matematiikka"), ("en", "Mathematics")),
    "fysiikka": (("fi", "Fysiikka"), ("en", "Physics")),
    "genetiikka": (("fi", "Genetiikka"), ("en", "Genetics")),
    "psykologia": (("fi", "Psykologia"), ("en", "Psychology")),
    "musiikki": (("fi", "Musiikki"), ("en", "Music")),
    "mytologia": (("fi", "Mytologia"), ("en", "Mythology")),
}

def _existing_atlas(root):
    root = Path(root).expanduser().resolve()
    dbfile = root / "wikipedia.sqlite3"
    if not dbfile.is_file():
        return None
    uri = "file:" + quote(str(dbfile), safe="/") + "?mode=ro"
    database = None
    try:
        database = sqlite3.connect(uri, uri=True, timeout=8)
        database.row_factory = sqlite3.Row
        database.execute("PRAGMA query_only=ON")
        database.execute("SELECT name FROM sqlite_master LIMIT 1").fetchone()
    except sqlite3.Error as exc:
        if database is not None:
            database.close()
        raise GoldenError("existing Knowledge Atlas database is unreadable") from exc
    # No creation, migration, UPDATE, FTS rebuild, external request or copying.
    return database

def atlas_links(
    library: GoldenLibrary, *, entry_id=None, language=None, limit=30,
    atlas_root=None,
):
    if language not in (None, "fi", "en"):
        raise GoldenError("knowledge atlas language must be fi or en")
    if type(limit) is not int or not 1 <= limit <= 60:
        raise GoldenError("knowledge atlas link limit must be 1..60")
    if entry_id is None:
        works = library.catalog(limit=20)
    else:
        selected = library.get(entry_id)
        if selected is None:
            raise GoldenError("unknown owner-selected work")
        works = [selected]
    total = library.status()["gold_selected_works"]
    candidate_hints = []
    seen = set()
    for work in works:
        for motif in work["motifs"]:
            for lang, title in CURATED_TITLE_HINTS.get(motif, ()):
                if language is not None and lang != language:
                    continue
                key = (work["entry_id"],lang,title)
                if key in seen:
                    continue
                seen.add(key)
                candidate_hints.append((work, motif, lang, title))
    root = atlas_root or DEFAULT_ATLAS_ROOT
    conn = _existing_atlas(root)
    available = conn is not None
    matches, unmatched, examined = [], 0, 0
    if conn is not None:
        try:
            # Validate existence without mutating schema. Missing old DB table
            # is a reportable incompatibility, never an invitation to rebuild.
            found = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='articles'"
            ).fetchone()
            if found is None:
                raise GoldenError("existing Knowledge Atlas lacks article table")
            for work, motif, lang, title in candidate_hints:
                if len(matches) >= limit:
                    break
                examined += 1
                row = conn.execute("""
                    SELECT language,page_id,title,revision_id,revision_at,
                           revision_permalink,contributors_history,
                           license_name,license_url,truncated
                    FROM articles WHERE language=? AND title=? LIMIT 1
                """, (lang, title)).fetchone()
                if row is None:
                    unmatched += 1
                    continue
                record = dict(row)
                matches.append({
                    "selected_work": work["entry_id"],
                    "work_title": work["title"],
                    "curated_theme": motif,
                    "lookup_hint_title": title,
                    "article": {
                        "language": record["language"],
                        "page_id": record["page_id"],
                        "title": record["title"],
                        "revision_id": record["revision_id"],
                        "revision_at": record["revision_at"],
                        "revision_url": record["revision_permalink"],
                        "attribution_url": record["contributors_history"],
                        "license_name": record["license_name"],
                        "license_url": record["license_url"],
                        "stored_article_truncated": bool(record["truncated"]),
                    },
                    "relationship": "curated_title_hint_and_real_local_index_hit",
                    "article_truth_verified": False,
                    "book_content_compared": False,
                })
        except sqlite3.Error as exc:
            raise GoldenError("Knowledge Atlas read-only lookup failed") from exc
        finally:
            conn.close()
    return {
        "kind": KIND,
        "installed": available,
        "selected_work_count_scanned": len(works),
        "total_selected_works": total,
        "partial_catalog_scan": entry_id is None and total > len(works),
        "curated_title_hints_total": len(candidate_hints),
        "hints_examined": examined,
        "hints_with_no_matching_indexed_page": unmatched,
        "matched_links": matches,
        "matched_count": len(matches),
        "truncated_results": available and examined < len(candidate_hints),
        "matching_not_confirmation_of_scientific_truth": True,
        "copyrighted_book_text_copied": False,
        "wikipedia_fulltext_copied": False,
        "no_database_creation": True,
        "core_memory_read": False, "core_memory_write": False,
        "model_api_calls": 0,
    }
