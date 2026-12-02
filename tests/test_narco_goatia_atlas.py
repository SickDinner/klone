"""Narco Goatia offline regression tests: trust, rights, Finnish metadata and 72 lenses."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from klone.narco_goatia_atlas import (
    API_PAGE_CAP, NarcoAtlas, NarcoAtlasError,
    _category_request, _digest, _safe_source_url, _slug,
    collect_category_index, council_view, main,
)
from klone.narco_goatia_book import plan as book_plan, render_markdown
from klone.narco_goatia_topics import (
    ALTERED_STATES, COUNCIL_RING_LENSES,
    JUNG_CONCEPTS, RESEARCH_LEADS, SOURCES,
    SUBSTANCES, SUBSTANCE_FAMILIES, blueprint,
)

def response(*, offset=0, subcategories=True, continuation=None):
    records = [{
        "pageid": 100 + j,
        "ns": 0, "title": "Public substance " + str(j)
    } for j in range(offset,offset+4)]
    if subcategories:
        records.append({
            "pageid": 1500,"ns":14,"title":"Category:Substance analogues"
        })
    data = {"query":{"categorymembers":records}}
    if continuation:
        data["continue"] = {"cmcontinue":continuation}
    return data


class NarcoGoatiaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "narco"
        self.atlas = NarcoAtlas(self.root)
        self.addCleanup(self.atlas.db.close)

    def test_book_has_96_original_finnish_chapter_outlines_not_fulltext(self):
        plan = book_plan()
        self.assertEqual(plan["volume_count"], 12)
        self.assertEqual(plan["chapter_count"], 96)
        self.assertEqual(plan["chapters_written"], 0)
        self.assertFalse(plan["licensed_source_fulltext_included"])
        self.assertFalse(plan["erowid_experiences_copied"])
        self.assertFalse(plan["user_private_experience_logs_collected"])
        ids = [chapter["chapter_id"]
               for v in plan["volumes"] for chapter in v["chapters"]]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertTrue(all(
            c["content_status"]=="suunniteltu_ei_kirjoitettu"
            for v in plan["volumes"] for c in v["chapters"]
        ))
        text = render_markdown()
        self.assertIn("C. G. Jung",text)
        self.assertIn("Erowid",text)
        self.assertEqual(text.count("### 03-"),8)

    def test_index_script_is_offline_by_default_and_valid_bash(self):
        import shutil,subprocess
        script=Path(__file__).resolve().parents[1]/(
            "scripts/klone-narco-goatia-phone.sh"
        )
        source=script.read_text(encoding="utf-8")
        self.assertIn("KLONE_NARCO_PUBLIC_INDEX_APPROVAL",source)
        self.assertIn("  book)",source)
        self.assertIn("  test)",source)
        if shutil.which("bash"):
            p=subprocess.run(["bash","-n",str(script)],
                             capture_output=True,text=True,check=False)
            self.assertEqual(p.returncode,0,p.stderr)

    def test_seed_contains_public_jung_and_non_drug_states(self):
        state = self.atlas.status()
        self.assertEqual(state["entry_counts"]["jung_kasite"], len(JUNG_CONCEPTS))
        self.assertEqual(state["entry_counts"]["tajunnantila"], len(ALTERED_STATES))
        self.assertEqual(state["entry_counts"]["substanssi"], len(SUBSTANCES))
        self.assertEqual(state["entry_counts"]["tutkimus"], len(RESEARCH_LEADS))
        self.assertEqual(state["entry_counts"]["kasitteet"], len(SUBSTANCE_FAMILIES))
        self.assertFalse(state["erowid_content_archived"])
        self.assertFalse(state["user_private_journal_collected"])
        self.assertEqual(state["indexed_psychonautwiki_pages"], 0)
        self.assertFalse(state["full_site_mirrors_completed"])

    def test_database_separate_from_wikipedia_and_core_memory(self):
        self.assertEqual(self.atlas.path.name,"narco_goatia.sqlite3")
        self.assertNotIn("knowledge-atlas",str(self.atlas.path))
        self.assertFalse(self.atlas.status()["main_memory_write"])
        self.assertFalse((self.root/"memory.sqlite3").exists())

    def test_blueprint_has_all_nine_council_lenses(self):
        p = blueprint()
        self.assertEqual(p["council_member_coverage"],72)
        self.assertEqual(len(p["council_ring_lenses"]),9)
        self.assertFalse(p["erowid_fulltext_or_experience_mining"])
        self.assertFalse(p["sources_full_mirrored"])
        self.assertTrue(p["original_finnish_summaries_only"])
        self.assertTrue(all(len(x)==3 for x in COUNCIL_RING_LENSES.values()))

    def test_jung_theories_are_explicitly_interpretive(self):
        for slug,fi,original,summary,state in JUNG_CONCEPTS:
            entry=self.atlas.get(slug)
            self.assertEqual(entry["kind"],"jung_kasite")
            self.assertEqual(entry["translation_state"],"oma_suomenkielinen")
            self.assertEqual(entry["evidence_status"],"teoreettinen_tulkinta")
            self.assertIn("jung_bibliography",
                          {s["source_id"] for s in entry["sources"]})
            self.assertGreater(len(summary),25)

    def test_research_leads_are_not_marked_verified(self):
        rec = self.atlas.get("tutkimus-niaf039")
        self.assertEqual(rec["evidence_status"],"tutkimusviite")
        self.assertEqual(rec["sources"][0]["source_id"],"pubmed")
        self.assertIn("doi.org",rec["sources"][0]["source_url"])
        self.assertEqual(rec["public_unverified"],1)
        self.assertTrue(all(
            x["evidence_status"]=="tutkimusviite"
            for x in self.atlas.list_entries(kind="tutkimus")["entries"]
        ))

    def test_finnish_search_and_source_attribution(self):
        s=self.atlas.search("kollektiivinen tiedostamaton",kind="jung_kasite")
        self.assertGreaterEqual(len(s["results"]),1)
        self.assertEqual(s["results"][0]["entry_id"],"jung-kollektiivinen")
        self.assertFalse(s["source_material_verified"])
        self.assertFalse(s["main_memory_write"])
        self.assertEqual(self.atlas.search("ketamiini")["results"][0]["entry_id"],
                         "aine-ketamiini")

    def test_bad_search_does_not_inject_sql_or_fts_query(self):
        before=self.atlas.status()["distinct_entries"]
        self.assertEqual(len(self.atlas.search('" OR 1=1 --')["results"]),0)
        with self.assertRaises(NarcoAtlasError):
            self.atlas.search("a"*181)
        with self.assertRaises(NarcoAtlasError):
            self.atlas.search("ketamiini",kind="illegal_kind")
        self.assertEqual(self.atlas.status()["distinct_entries"],before)

    def test_seed_is_idempotent_and_preserves_reviewed_finnish_entry(self):
        count=self.atlas.status()["distinct_entries"]
        self.atlas.seed()
        self.assertEqual(self.atlas.status()["distinct_entries"],count)
        self.assertEqual(self.atlas.get("jung-varjo")["title_fi"],"Varjo")

    def test_bad_links_rejected_and_erowid_requires_permission(self):
        with self.assertRaisesRegex(NarcoAtlasError,"allowed provider"):
            self.atlas.link(entry_id="aine-lsd",source_id="erowid",
                            url="https://evil.example/experience")
        with self.assertRaisesRegex(NarcoAtlasError,"unknown source"):
            self.atlas.link(entry_id="aine-lsd",source_id="unknown",
                            url="https://evil.example/")
        self.assertEqual(
            self.atlas.link(entry_id="aine-lsd",source_id="erowid",
                            url="https://www.erowid.org/psychoactives/psychoactives.shtml"),
            "link_only_permission_required"
        )
        self.assertFalse(any(
            x["permission_state"]=="fulltext_allowed"
            for x in self.atlas.get("aine-lsd")["sources"]
        ))

    def test_two_independent_source_attributions_can_coexist(self):
        self.atlas.link(entry_id="aine-lsd",source_id="psychonautwiki",
                        url="https://psychonautwiki.org/wiki/LSD",page_id=123)
        self.atlas.link(entry_id="aine-lsd",source_id="erowid",
                        url="https://www.erowid.org/psychoactives/psychoactives.shtml")
        ids={x["source_id"] for x in self.atlas.get("aine-lsd")["sources"]}
        self.assertEqual(ids,{"erowid","psychonautwiki"})

    def test_source_page_imports_title_metadata_only(self):
        data=response(subcategories=False)
        out=self.atlas.integrate_category_response(
            kind="substanssi",category="Category:Substance",payload=data
        )
        self.assertEqual(out["new_metadata_titles"],4)
        self.assertFalse(out["full_article_text_copied"])
        one=self.atlas.get("pw-substanssi-100")
        self.assertEqual(one["translation_state"],"kaannos_odottaa")
        self.assertEqual(one["summary_fi"],"")
        self.assertEqual(one["sources"][0]["source_page_id"],100)
        self.assertEqual(one["sources"][0]["source_revision_id"],None)
        self.assertEqual(one["sources"][0]["source_license"],
                         "cc_by_sa_4_unless_excepted")
        self.assertTrue(
            one["sources"][0]["source_url"].startswith("https://psychonautwiki.org")
        )
        self.assertEqual(self.atlas.status()["indexed_psychonautwiki_pages"],4)

    def test_known_english_title_is_one_finnish_substance_not_duplicate(self):
        before=self.atlas.status()["distinct_entries"]
        payload={
            "query":{"categorymembers":[
                {"pageid":10101,"ns":0,"title":"Ketamine"},
                {"pageid":10102,"ns":0,"title":"LSD"},
                {"pageid":10103,"ns":0,"title":"S-Ketamine"},
            ]}
        }
        result=self.atlas.integrate_category_response(
            kind="substanssi",category="Category:Substance",payload=payload
        )
        self.assertEqual(result["linked_existing_curated_substances"],2)
        self.assertEqual(result["new_metadata_titles"],1)
        self.assertEqual(self.atlas.status()["distinct_entries"],before+1)
        self.assertEqual(
            self.atlas.get("aine-ketamiini")["sources"][0]["source_page_id"],
            10101
        )
        self.assertEqual(
            self.atlas.get("aine-lsd")["sources"][0]["source_page_id"],
            10102
        )
        self.assertIsNotNone(self.atlas.get("pw-substanssi-10103"))
        self.assertIsNone(self.atlas.get("aine-s-ketamiini"))

    def test_effect_catalog_uses_valid_id_and_not_substance_kind(self):
        self.atlas.integrate_category_response(
            kind="subjektiivinen_vaikutus",
            category="Category:Effect",payload=response(subcategories=False)
        )
        found=self.atlas.get("pw-subjektiivinen-vaikutus-100")
        self.assertEqual(found["kind"],"subjektiivinen_vaikutus")
        self.assertEqual(found["translation_state"],"kaannos_odottaa")

    def test_nested_categories_and_resume_with_cursors(self):
        first=self.atlas.integrate_category_response(
            kind="substanssi",category="Category:Substance",
            payload=response(continuation="page%7C100")
        )
        self.assertTrue(first["more_pages_in_category"])
        job=self.atlas.category_job("substanssi")
        self.assertEqual(job["category"],"Category:Substance")
        self.assertEqual(job["next_continue"],"page%7C100")
        self.atlas.integrate_category_response(
            kind="substanssi",category="Category:Substance",
            payload=response(offset=4,continuation=None)
        )
        job2=self.atlas.category_job("substanssi")
        self.assertEqual(job2["category"],"Category:Substance analogues")
        self.assertEqual(job2["depth"],1)
        self.assertEqual(self.atlas.status()["indexed_psychonautwiki_pages"],8)

    def test_bad_generator_payloads_do_not_advance_cursor(self):
        for bad in (
            {"error":{"code":"maxlag"}},
            {"query":{"categorymembers":"wrong"}},
            {"query":{"categorymembers":[{"pageid":42,"ns":0,"title":None}]}},
            {"query":{"categorymembers":[{"pageid":0,"ns":0,"title":"X"}]}},
            {"query":{"categorymembers":[]}, "continue":{"cmcontinue":"x"*800}},
            {"query":{"categorymembers":[{"pageid":k+1,"ns":0,"title":"x"}
                                               for k in range(API_PAGE_CAP+1)]}},
        ):
            with self.assertRaises(NarcoAtlasError):
                self.atlas.integrate_category_response(
                    kind="substanssi",category="Category:Substance",payload=bad)
            self.assertEqual(self.atlas.category_job("substanssi")["next_continue"],None)

    def test_mocked_category_fetch_two_requests_zero_model_calls(self):
        calls=[]
        def sender(kind,category,cursor,*,user_agent):
            calls.append((kind,category,cursor))
            if len(calls)==1:
                return response(continuation="after-1")
            return response(offset=4,continuation=None)
        with patch("klone.narco_goatia_atlas.time.sleep") as asleep:
            result=collect_category_index(
                self.atlas,kind="substanssi",requests=2,delay=1.5,
                user_agent="KLONE-NarcoGoatia/0.1 (https://github.com/SickDinner/klone)",
                sender=sender,
            )
        self.assertEqual(result["api_requests"],2)
        self.assertEqual(self.atlas.status()["indexed_psychonautwiki_pages"],8)
        self.assertFalse(result["erowid_content_copied"] if "erowid_content_copied" in result
                         else result["after"]["erowid_content_archived"])
        self.assertFalse(result["main_memory_write"])
        asleep.assert_called_once()

    def test_rate_limit_failure_does_not_auto_retry(self):
        calls=[]
        def failed(*args,**kwargs):
            calls.append("called")
            raise NarcoAtlasError("429")
        with self.assertRaises(NarcoAtlasError):
            collect_category_index(
                self.atlas,kind="substanssi",requests=3,
                user_agent="KLONE public research (https://github.com/SickDinner/klone)",
                sender=failed,
            )
        self.assertEqual(len(calls),1)
        self.assertIsNone(self.atlas.category_job("substanssi")["next_continue"])

    def test_review_own_finnish_summary_without_copying_source(self):
        self.atlas.integrate_category_response(
            kind="substanssi",category="Category:Substance",
            payload=response(subcategories=False)
        )
        out=self.atlas.review_translation(
            "pw-substanssi-100",title_fi="Kokeellinen otsikko",
            summary_fi="Alustava suomenkielinen kuvaus lähteiden arviointia varten.",
            reviewer="Paikallinen toimitus"
        )
        self.assertEqual(out["translation_state"],"kaannos_tarkistettu")
        self.assertEqual(self.atlas.status()["translation_pending"],3)
        self.atlas.seed()
        self.assertEqual(self.atlas.get("pw-substanssi-100")["title_fi"],
                         "Kokeellinen otsikko")
        with self.assertRaises(NarcoAtlasError):
            self.atlas.review_translation(
                "jung-varjo",title_fi="Varjo",
                summary_fi="Jungin tulkinnan historiallinen sanasto.",
                reviewer="Paikallinen toimitus"
            )

    def test_council_role_identities_remain_original_and_no_memory_writes(self):
        result=council_view(self.atlas,ring_id=3,question="Varjo")
        self.assertEqual(len(result["members"]),8)
        self.assertEqual(result["disciplinary_lenses"],
                         list(COUNCIL_RING_LENSES[3]))
        self.assertTrue(result["jung_concepts_are_interpretations_not_neuroscience_proofs"])
        self.assertFalse(result["memory_write"])
        self.assertEqual(result["model_api_calls"],0)
        self.assertEqual(result["report_sha256"],_digest({
            k:v for k,v in result.items() if k!="report_sha256"
        }))
        with self.assertRaises(NarcoAtlasError):
            council_view(self.atlas,ring_id=10,question="Varjo")

    def test_cli_is_offline_by_default_and_no_api_called(self):
        with patch("klone.narco_goatia_atlas._category_request",
                   side_effect=AssertionError("network should be disabled")):
            main(["--root",str(self.root),"status"])
            main(["--root",str(self.root),"search","individuaatio"])
            with self.assertRaises(SystemExit):
                main(["--root",str(self.root),"collect",
                      "--scope","substanssi","--requests","1"])

    def test_schema_blocks_oversized_or_invalid_entries(self):
        record = {
            "entry_id":"manual", "kind":"jung_kasite",
            "title_original":"X", "title_fi":"X",
            "summary_fi":"x"*2501, "domain":"x",
            "evidence_status":"teoreettinen_tulkinta",
            "translation_state":"oma_suomenkielinen",
            "origin":"editorial"
        }
        with self.assertRaises(NarcoAtlasError):
            self.atlas.insert(record)
        record["summary_fi"]="short"
        record["entry_id"]="../path"
        with self.assertRaises(NarcoAtlasError):
            self.atlas.insert(record)

    def test_no_operational_drug_dose_or_production_material_in_seed(self):
        seed=blueprint()
        self.assertFalse(seed["controlled_dose_or_production_instructions"])
        self.assertTrue(seed["original_finnish_summaries_only"])
        self.assertEqual(self.atlas.status()["licensed_text_translated_total"],0)


if __name__=="__main__":
    unittest.main()
