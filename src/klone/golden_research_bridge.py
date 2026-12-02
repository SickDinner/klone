"""Read-only, evidence-labeled thematic questions from owner-selected Gold Books.

A match in curator-supplied motifs is NOT an assertion that the work proves
any statement, contains a specific passage, or predicts owner's psychology.
No user diary data, network access, model requests or main memory reads.
"""
from __future__ import annotations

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

def research_questions(library: GoldenLibrary, *, entry_id=None, limit=30):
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
    return {
        "kind": KIND,
        "work_count": len(entries),
        "total_selected_works": total,
        "partial_catalog_scan": entry_id is None and total > len(entries),
        "research_questions": topics[:limit],
        "total_candidates_before_limit": len(topics),
        "no_inference_from_user_health_or_psychology": True,
        "no_external_content_copied": True,
        "no_automatic_experiment_executed": True,
        "core_memory_read": False,
        "core_memory_write": False,
        "model_api_calls": 0,
    }
