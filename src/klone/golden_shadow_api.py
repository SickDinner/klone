"""Read-only public Golden Library and fictional Satukomitea API.

No personal profile inference, no direct KLONE event feed, no fulltext
scraping, no private Memory Core access, no agent/tool execution.
"""
from pathlib import Path
from ipaddress import ip_address
from fastapi import APIRouter, HTTPException, Query, Request

from .golden_library import (
    DEFAULT_ROOT, DB_NAME, GoldenLibrary, GoldenError,
    blueprint as golden_blueprint, TYPES,
)
from .shadow_home import (
    blueprint as shadow_blueprint, CAST, SCENE_EVENTS,
    scene, dialogue_metrics, ShadowError,
)

router = APIRouter(prefix="/api/golden-shadow", tags=["golden-shadow"])


def _loopback_only(request: Request):
    # Bibliographic choices can reveal personal preferences. The dashboard
    # is local-only until a real owner-auth boundary is introduced.
    peer = request.client.host if request.client else ""
    if peer == "testclient":  # Starlette's in-process test transport only.
        return
    try:
        allowed = ip_address(peer).is_loopback
    except ValueError:
        allowed = False
    if not allowed:
        raise HTTPException(status_code=403,
                            detail="private Gold Library: local device only")


def _existing_library():
    if not (DEFAULT_ROOT / DB_NAME).is_file():
        raise HTTPException(
            status_code=404, detail="Kultakantiset not initialized; run Termux init"
        )
    return GoldenLibrary(DEFAULT_ROOT, read_only=True)


@router.get("/plan")
def get_plan():
    return {
        "kind": "klone-golden-shadow-plan-v1",
        "golden_library": golden_blueprint(),
        "fictional_sandbox": shadow_blueprint(),
        "read_only": True, "core_memory_write": False,
        "model_api_calls": 0,
    }


@router.get("/status")
def get_status(request: Request):
    _loopback_only(request)
    if not (DEFAULT_ROOT / DB_NAME).is_file():
        result = {
            "kind": "klone-golden-library-v1",
            "installed": False,
            "gold_selected_works": 0,
            "digital_fulltexts_archived": 0,
            "user_profiler_enabled": False,
            "core_memory_write": False,
        }
    else:
        with _existing_library() as library:
            result = library.status()
            result["installed"] = True
    return {
        "golden": result,
        "shadow": {
            "characters": len(CAST),
            "live_core_read": False, "background_agents": False,
            "can_change_klone": False,
            "all_virtual_characters_fictional": True,
        },
        "model_api_calls": 0,
    }


@router.get("/library/catalog")
def get_catalog(request: Request, kind: str | None = None,
                limit: int = Query(default=100, ge=1, le=300)):
    _loopback_only(request)
    if kind is not None and kind not in TYPES:
        raise HTTPException(status_code=400, detail="unknown media type")
    try:
        with _existing_library() as library:
            return {
                "kind": "klone-golden-catalog-v1",
                "entries": library.catalog(kind=kind, limit=limit),
                "owner_selected_not_scientific_evidence": True,
                "source_rights_apply": True,
                "model_api_calls": 0,
            }
    except GoldenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/library/connections")
def get_connections(request: Request,
                    limit: int = Query(default=80, ge=1, le=250)):
    _loopback_only(request)
    with _existing_library() as library:
        return library.connections(limit=limit)


@router.get("/shadow/cast")
def get_cast():
    return {
        "kind": "klone-shadow-original-fictional-cast-v1",
        "characters": [dict(x) for x in CAST],
        "not_independent_model_agents": True,
        "can_execute_actions": False,
    }


@router.get("/shadow/scene")
def get_scene(
    event: str = Query(default="quiet", max_length=50),
    tick: int = Query(default=0, ge=0, le=100000),
    topic: str = Query(default="", max_length=100)
):
    if event not in SCENE_EVENTS:
        raise HTTPException(status_code=400, detail="event not allowlisted")
    try:
        result = scene(event=event, tick=tick, topic=topic)
        result["dialogue_metrics"] = dialogue_metrics(result)
        return result
    except ShadowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/shadow/home")
def get_home():
    data = shadow_blueprint()
    return {
        "kind": "klone-shadow-home-floorplan-v1",
        "rooms": data["virtual_home_rooms"],
        "relationships": data["group_relationships"],
        "all_characters_simulated": True,
        "no_persistent_virtual_creatures": True,
        "no_private_data_feed": True,
        "core_memory_write": False,
    }
