"""Narco Goatia Finnish read-only research API.

No remote fetch, doses, purchase, medical advice, writable journals or GPT
calls from these GET endpoints. A local metadata DB is not promoted to truth.
"""
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query

from .narco_goatia_atlas import (
    DB_NAME, KIND_ORDER, NarcoAtlas, NarcoAtlasError,
    council_view,
)
from .narco_goatia_book import plan as book_plan
from .narco_goatia_topics import (
    COUNCIL_RING_LENSES, SOURCES, blueprint,
)

router = APIRouter(prefix="/api/narco-goatia", tags=["narco-goatia"])
DEFAULT_ROOT = Path.home() / "klone-var/narco-goatia"


def _existing():
    # GETs must not implicitly begin ingestion, browsing or data creation.
    if not (DEFAULT_ROOT / DB_NAME).is_file():
        raise HTTPException(
            status_code=404, detail="Narco Goatia not initialized in Termux"
        )
    return NarcoAtlas(DEFAULT_ROOT, read_only=True)


@router.get("/plan")
def get_plan():
    return blueprint()


@router.get("/sources")
def get_sources():
    return {
        "kind": "narco-goatia-sources-v1",
        "sources": list(SOURCES), "model_api_calls": 0,
        "erowid_experience_scraping": False,
    }


@router.get("/status")
def get_status():
    if not (DEFAULT_ROOT / DB_NAME).is_file():
        return {
            "kind": "narco-goatia-taxonomy-v1",
            "installed": False, "distinct_entries": 0,
            "full_site_mirrors_completed": False,
            "model_api_calls": 0, "main_memory_write": False,
        }
    with _existing() as atlas:
        s = atlas.status()
        s["installed"] = True
        return s


@router.get("/book")
def get_book():
    return book_plan()


@router.get("/jung")
def get_jung_concepts(limit: int = Query(default=50, ge=1, le=100)):
    with _existing() as atlas:
        result = atlas.list_entries(kind="jung_kasite", limit=limit)
        return result


@router.get("/catalog")
def get_catalog(kind: str | None = None,
                limit: int = Query(default=40, ge=1, le=100),
                offset: int = Query(default=0, ge=0, le=200000)):
    if kind is not None and kind not in KIND_ORDER:
        raise HTTPException(status_code=400, detail="unknown research category")
    try:
        with _existing() as atlas:
            return atlas.list_entries(kind=kind, limit=limit, offset=offset)
    except NarcoAtlasError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/search")
def get_search(q: str = Query(min_length=2, max_length=180),
               kind: str | None = None,
               limit: int = Query(default=15, ge=1, le=50)):
    if kind is not None and kind not in KIND_ORDER:
        raise HTTPException(status_code=400, detail="unknown research category")
    try:
        with _existing() as atlas:
            return atlas.search(q, kind=kind, limit=limit)
    except NarcoAtlasError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/council/{ring_id}")
def get_council(ring_id: int,
                q: str = Query(min_length=2, max_length=180)):
    if ring_id not in COUNCIL_RING_LENSES:
        raise HTTPException(status_code=400, detail="unknown Council72 ring")
    try:
        with _existing() as atlas:
            return council_view(atlas, ring_id=ring_id, question=q)
    except NarcoAtlasError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/compare")
def get_comparison(ids: str = Query(min_length=4, max_length=400)):
    names = ids.split(",")
    if len(names) < 2 or len(names) > 4 or len(set(names)) != len(names):
        raise HTTPException(status_code=400, detail="compare 2..4 unique entry IDs")
    with _existing() as atlas:
        entries = [atlas.get(e.strip()) for e in names]
    if any(v is None for v in entries):
        raise HTTPException(status_code=404, detail="comparison entry not found")
    return {
        "kind": "narco-goatia-comparison-v1",
        "items": entries,
        "comparison_is_source_based_not_use_guidance": True,
        "interpretive_jung_concepts_not_equivalent_to_clinical_outcomes": True,
        "scientific_truth_verified": False,
        "model_api_calls": 0, "memory_write": False,
    }


@router.get("/entry/{entry_id}")
def get_entry(entry_id: str):
    with _existing() as atlas:
        record = atlas.get(entry_id)
    if record is None:
        raise HTTPException(status_code=404, detail="atlas entry not found")
    return record
