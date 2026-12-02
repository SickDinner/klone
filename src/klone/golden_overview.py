"""Read-only, honest cross-library coverage for KLONE's Golden page.

Source counts are installed local records, not website-mirror totals,
scientific facts, language competence or autonomous background activity.
"""
from pathlib import Path
import sqlite3

from .golden_library import GoldenLibrary, GoldenError
from .golden_atlas_bridge import _existing_atlas
from .narco_goatia_atlas import NarcoAtlas, DB_NAME as NARCO_DB
from .knowledge_atlas import TARGET_UNIQUE_ARTICLES

KIND="klone-golden-multilibrary-readiness-v1"

def overview(library: GoldenLibrary, *, atlas_root=None, narco_root=None):
    owner=library.status()
    atlas_root = Path(atlas_root or Path.home()/"klone-var/knowledge-atlas")
    narco_root = Path(narco_root or Path.home()/"klone-var/narco-goatia")
    atlas={
        "installed":False,
        "distinct_articles":0,
        "target_articles":TARGET_UNIQUE_ARTICLES,
        "languages":{},
        "review_status":"index_not_installed",
    }
    conn=_existing_atlas(atlas_root)
    if conn is not None:
        try:
            pages=conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
            languages=dict(conn.execute(
                "SELECT language,COUNT(*) FROM articles GROUP BY language"
            ).fetchall())
        except sqlite3.Error as exc:
            raise GoldenError("Knowledge Atlas status read failed") from exc
        finally:
            conn.close()
        atlas.update({
            "installed":True,
            "distinct_articles":pages,
            "languages":languages,
            "review_status":"index_metadata_only_not_fact_verified",
        })

    narco={
        "installed":False, "distinct_concepts":0,
        "psychonautwiki_indexed_entries":0,
        "erowid_fulltext_mirrored":False,
        "review_status":"index_not_installed",
    }
    if (narco_root / NARCO_DB).is_file():
        with NarcoAtlas(narco_root,read_only=True) as db:
            stats=db.status()
        narco.update({
            "installed":True,
            "distinct_concepts":stats["distinct_entries"],
            "entry_counts":stats["entry_counts"],
            "psychonautwiki_indexed_entries":stats[
                "indexed_psychonautwiki_pages"
            ],
            "erowid_fulltext_mirrored":False,
            "review_status":"curated_and_indexed_metadata_not_fact_verified",
        })
    return {
        "kind":KIND,
        "owner_selected_gold_works":owner["gold_selected_works"],
        "knowledge_atlas":atlas,
        "narco_goatia":narco,
        "status_is_not_scientific_validation":True,
        "automatic_data_collection_triggered":False,
        "personal_psychological_profile_created":False,
        "model_api_calls":0,
        "core_memory_read":False,"core_memory_write":False,
    }
