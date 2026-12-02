"""Read-only, evidence-labeled thematic questions from owner-selected Gold Books.

A match in curator-supplied motifs is NOT an assertion that the work proves
any statement, contains a specific passage, or predicts owner's psychology.
No user diary data, network access, model requests or main memory reads.
"""
from __future__ import annotations

from pathlib import Path

from .golden_library import GoldenLibrary, GoldenError

KIND = "klone-golden-narco-research-bridges-v1"
# Only reference *existing concept identifiers* in Narco Goatia's
# editorial taxonomy, and never its private or copyrighted source texts.
BRIDGES = (
    {
        "theme": "tietoisuus",
        "narco_entry_id": "jung-minuus",
        "question_fi": "Miten eri aikakausien käsitykset minuudesta eroavat empiirisistä tietoisuusmalleista?",
        "discipline": "filosofia ja kognitiotiede",
    },
    {
        "theme": "tietoisuus",
        "narco_entry_id": "tila-mystinen-kokemus",
        "question_fi": "Miten subjektiivisen tajunnankokemuksen kuvaukset erotetaan mitattavista vaikutuksista?",
        "discipline": "fenomenologia ja neurotiede",
    },
    {
        "theme": "psykofarmakologian-historia",
        "narco_entry_id": "perhe-serotonergiset-psykedeelit",
        "question_fi": "Miten tutkimushistorialliset käsitteet ja nykyiset farmakologiset luokitukset eroavat?",
        "discipline": "farmakologian historia",
    },
    {
        "theme": "kokemustutkimus",
        "narco_entry_id": "tila-hallusinaatio",
        "question_fi": "Miten kokemuskerronnan valikoitumisharhat vaikuttavat havaintojen tulkintaan?",
        "discipline": "kokemustutkimuksen metodologia",
    },
    {
        "theme": "tutkimusetiikka",
        "narco_entry_id": "jung-arkkityyppi",
        "question_fi": "Miten symbolitulkinta voidaan erottaa testattavista ennusteista ja eettisesti analysoitavista väitteistä?",
        "discipline": "tutkimusetiikka ja tieteenfilosofia",
    },
    {
        "theme": "kulttuurihistoria",
        "narco_entry_id": "jung-unisymboliikka",
        "question_fi": "Miten kulttuurinen symboliikka vaikuttaa kokemusten merkityksellistämiseen ilman universaaleja tulkintaoletuksia?",
        "discipline": "kulttuurihistoria",
    },
)

def research_questions(library: GoldenLibrary, *, entry_id=None, limit=30,
                       narco_root=None):
    """Emit bounded curiosity leads; never claim primary-source validation."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise GoldenError("invalid research question limit")
    if entry_id is not None and not (
        type(entry_id) is str and 2 <= len(entry_id) <= 120
    ):
        raise GoldenError("invalid selected work ID")
    total = library.status()["gold_selected_works"]
    if entry_id is not None:
        selected = library.get(entry_id)
        if selected is None:
            raise GoldenError("unknown owner-selected work")
        entries = [selected]
    else:
        entries = library.catalog(limit=300)
    topics = []
    for item in entries:
        for link in BRIDGES:
            if link["theme"] not in item["motifs"]:
                continue
            topics.append({
                "selected_work": item["entry_id"],
                "work_title": item["title"],
                "shared_curator_theme": link["theme"],
                "related_narco_entry_id": link["narco_entry_id"],
                "research_question_fi": link["question_fi"],
                "discipline": link["discipline"],
                "relationship": "editorial_hypothesis_only",
                "work_content_examined": False,
                "narco_claim_verified": False,
            })
    visible = topics[:limit]
    # Resolve curated subject IDs against a *real*, installed local
    # Narco Goatia DB without creating it, writing to it or reaching network.
    # No scientific validity is implied by an ID being present.
    from .narco_goatia_atlas import NarcoAtlas, DB_NAME
    root = Path(narco_root or Path.home() / "klone-var/narco-goatia")
    installed = (root / DB_NAME).is_file()
    resolved = 0
    if installed:
        with NarcoAtlas(root, read_only=True) as narco:
            for question in visible:
                entry = narco.get(question["related_narco_entry_id"])
                if entry is None:
                    question["narco_indexed_locally"] = False
                    continue
                resolved += 1
                question["narco_indexed_locally"] = True
                question["narco_title_fi"] = entry["title_fi"]
                question["narco_evidence_status"] = entry["evidence_status"]
                question["narco_translation_state"] = entry["translation_state"]
                question["narco_public_source_refs"] = [
                    {"source_id": src["source_id"],
                     "source_url": src["source_url"],
                     "rights": src["source_license"]}
                    for src in entry["sources"][:2]
                ]
    else:
        for question in visible:
            question["narco_indexed_locally"] = False

    return {
        "kind": KIND,
        "work_count": len(entries),
        "total_selected_works": total,
        "partial_catalog_scan": entry_id is None and total > len(entries),
        "research_questions": visible,
        "total_candidates_before_limit": len(topics),
        "narco_atlas_installed": installed,
        "narco_reference_ids_resolved": resolved,
        "narco_matches_are_index_entries_not_evidence": True,
        "no_inference_from_user_health_or_psychology": True,
        "no_external_content_copied": True,
        "no_automatic_experiment_executed": True,
        "core_memory_read": False,
        "core_memory_write": False,
        "model_api_calls": 0,
    }
