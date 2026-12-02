"""KLONE Kultakantiset / owner-curated cultural library — read-only local API.

Independently mounted without imports from Shadow Home or any character code.
No automatic interest inference, no media downloads, no Memory Core access.
"""
from ipaddress import ip_address
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query, Request

from .golden_library import (
    DEFAULT_ROOT, DB_NAME, GoldenLibrary, GoldenError, TYPES,
    blueprint,
)
from .golden_research_bridge import research_questions
from .golden_atlas_bridge import atlas_links
from .golden_library_maintenance import health
from .golden_overview import overview

router = APIRouter(prefix="/api/golden-library", tags=["golden-library"])

def _local_only(request: Request):
    # This is defense-in-depth, NOT authentication. Deploy only on localhost.
    peer = request.client.host if request.client else ""
    if peer == "testclient":
        return
    try:
        if ip_address(peer).is_loopback:
            return
    except ValueError:
        pass
    raise HTTPException(
        status_code=403,
        detail="Kultakantiset: henkilökohtainen kirjasto vain paikalliselle laitteelle"
    )

def _existing():
    if not (DEFAULT_ROOT / DB_NAME).is_file():
        raise HTTPException(
            status_code=404, detail="Kultakantiset ei ole alustettu Termuxissa"
        )
    return GoldenLibrary(DEFAULT_ROOT, read_only=True)

@router.get("/plan")
def get_plan(request: Request):
    _local_only(request)
    return blueprint()

@router.get("/status")
def get_status(request: Request):
    _local_only(request)
    if not (DEFAULT_ROOT / DB_NAME).is_file():
        return {
            "kind": "klone-golden-library-v1",
            "installed": False,
            "gold_selected_works": 0,
            "core_memory_read": False, "core_memory_write": False,
            "model_api_calls": 0,
        }
    with _existing() as library:
        result = library.status()
    result["installed"] = True
    return result

@router.get("/overview")
def get_overview(request: Request):
    _local_only(request)
    with _existing() as library:
        return overview(library)


@router.get("/health")
def get_health(request: Request):
    _local_only(request)
    with _existing() as library:
        return health(library)


@router.get("/catalog")
def get_catalog(
    request: Request,
    kind: str | None = None,
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0, le=20000),
):
    _local_only(request)
    if kind is not None and kind not in TYPES:
        raise HTTPException(status_code=400, detail="tuntematon mediatyyppi")
    with _existing() as library:
        entries = library.catalog(kind=kind, limit=limit, offset=offset)
    return {
        "kind": "klone-golden-catalog-v1",
        "entries": entries,
        "limit": limit,
        "offset": offset,
        "owner_selected_not_scientific_evidence": True,
        "copyrighted_fulltext_archived": False,
        "model_api_calls": 0,
        "core_memory_write": False,
    }

@router.get("/search")
def get_search(
    request: Request,
    q: str = Query(min_length=2, max_length=160),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=20000),
):
    _local_only(request)
    try:
        with _existing() as library:
            return library.search(q, limit=limit, offset=offset)
    except GoldenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/connections")
def get_connections(
    request: Request,
    limit: int = Query(default=80, ge=1, le=250),
):
    _local_only(request)
    with _existing() as library:
        return library.connections(limit=limit)

@router.get("/research")
def get_research(
    request: Request,
    entry_id: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=30, ge=1, le=100),
):
    _local_only(request)
    try:
        with _existing() as library:
            return research_questions(library, entry_id=entry_id, limit=limit)
    except GoldenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

@router.get("/atlas")
def get_atlas_links(
    request: Request,
    entry_id: str | None = Query(default=None,max_length=120),
    language: str | None = Query(default=None, max_length=2),
    limit: int = Query(default=30, ge=1, le=60),
):
    _local_only(request)
    try:
        with _existing() as library:
            return atlas_links(library,entry_id=entry_id,
                               language=language,limit=limit)
    except GoldenError as exc:
        raise HTTPException(status_code=400,detail=str(exc)) from None


@router.get("/entry/{entry_id}")
def get_entry(request: Request, entry_id: str):
    _local_only(request)
    try:
        with _existing() as library:
            record = library.get(entry_id)
    except GoldenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    if record is None:
        raise HTTPException(status_code=404, detail="teosta ei löydy")
    return {
        "kind": "klone-golden-entry-v1",
        "entry": record, "model_api_calls": 0, "core_memory_write": False,
    }
