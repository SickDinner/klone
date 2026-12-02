"""Kultakantiset and Varjokerros: owner curation and sandbox trust contract."""
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from klone.golden_library import (
    DB_NAME, GoldenError, GoldenLibrary,
    SEED_GOLD, SOURCES, blueprint as golden_plan, validate_item,
)
from klone.shadow_home import (
    CAST, ROOMS, RELATIONS, SCENE_EVENTS,
    blueprint as shadow_plan, scene, dialogue_metrics, ShadowError,
)


class GoldenShadowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"golden-library"
        self.lib=GoldenLibrary(self.root)
        self.addCleanup(self.lib.db.close)

    def test_explicit_owner_choice_is_gold_not_recommendation(self):
        values=self.lib.catalog()
        self.assertEqual(len(values),2)
        self.assertEqual({x["entry_id"] for x in values},{"pihkal","tihkal"})
        self.assertTrue(all(x["selected_by_owner"]==1 for x in values))
        self.assertTrue(all(x["scientific_truth_verified"]==0 for x in values))
        self.assertTrue(all(x["fulltext_archived"]==0 for x in values))
        self.assertEqual(self.lib.status()["explicit_selection_provenance_receipts"],2)
        self.assertFalse(self.lib.status()["user_profiler_enabled"])

    def test_pi_ti_hkal_book_parts_rights_retained(self):
        works={x["entry_id"]:x for x in self.lib.catalog()}
        self.assertEqual(works["pihkal"]["publication_year"],1991)
        self.assertEqual(works["tihkal"]["publication_year"],1997)
        self.assertIn("Ensimmäisen osan",works["pihkal"]["rights_note"])
        self.assertIn("Ensimmäinen osa suojattu",works["tihkal"]["rights_note"])
        self.assertIn("ei-kaupallisin",works["tihkal"]["rights_note"])
        self.assertTrue(all(x["original_url"].startswith(
            "https://www.erowid.org/library/books_online/"
        ) for x in works.values()))
        self.assertFalse(self.lib.status()["copyrighted_books_mirrored"])
        self.assertEqual(self.lib.status()["digital_fulltexts_archived"],0)

    def test_consent_required_for_owner_selected_golden_media(self):
        item = {
            "entry_id": "original-painting", "title": "Omistajan maalaus",
            "author": "Omistaja", "publication_year": 2026,
            "type": "taide", "motifs": ["symbolit", "luovuus"],
            "owner_context": "Omistaja valitsi teoksen mukaan.",
            "original_url": "owner://no-source-link",
            "rights_note": "Omistajan teos, oikeudet vielä tarkistettava",
            "digital_access": "metadata_only_rights_unchecked",
            "source_note": "owner_explicit_cli",
        }
        with self.assertRaisesRegex(GoldenError,"explicit"):
            self.lib.add(item,selection_source="unknown")
        with self.assertRaisesRegex(GoldenError,"forged"):
            self.lib.add(item,selection_source=SOURCES[0])
        self.assertTrue(self.lib.add(item,selection_source=SOURCES[1]))
        self.assertFalse(self.lib.add(item,selection_source=SOURCES[1]))
        self.assertEqual(self.lib.status()["gold_selected_works"],3)
        self.assertEqual(self.lib.status()["explicit_selection_provenance_receipts"],3)
        self.assertEqual(self.lib.catalog(kind="taide")[0]["title"],"Omistajan maalaus")

    def test_owner_unselect_blocks_future_seed_resurrection(self):
        with self.assertRaisesRegex(GoldenError,"confirm"):
            self.lib.remove("pihkal")
        self.assertTrue(self.lib.remove("pihkal",owner_confirmed=True))
        self.assertEqual(self.lib.status()["gold_selected_works"],1)
        self.assertEqual(self.lib.catalog()[0]["entry_id"],"tihkal")
        self.assertEqual(
            self.lib.db.execute(
                "SELECT COUNT(*) FROM excluded_seed_books WHERE entry_id='pihkal'"
            ).fetchone()[0],1
        )
        self.assertFalse(self.lib.remove("pihkal",owner_confirmed=True))
        with GoldenLibrary(self.root) as reopened:
            self.assertEqual(reopened.status()["gold_selected_works"],1)
            self.assertEqual(reopened.catalog()[0]["entry_id"],"tihkal")
            # No automatic restoration even after multiple starts.
        with GoldenLibrary(self.root) as again:
            self.assertEqual(again.status()["gold_selected_works"],1)
        self.assertEqual(
            self.lib.db.execute(
                "SELECT event_name FROM audit ORDER BY audit_id DESC LIMIT 1"
            ).fetchone()[0],"owner_unselected"
        )
        self.assertFalse(self.lib.status()["core_memory_write"])

    def test_read_only_sqlite_cannot_modify_gold_or_receipts(self):
        before=self.lib.status()["gold_selected_works"]
        with GoldenLibrary(self.root,read_only=True) as db:
            self.assertTrue(db.read_only)
            self.assertEqual(db.status()["gold_selected_works"],before)
            with self.assertRaises(sqlite3.OperationalError):
                db.db.execute("DELETE FROM works")
            with self.assertRaisesRegex(GoldenError,"read-only"):
                db.add(SEED_GOLD[0],selection_source=SOURCES[1])
        self.assertEqual(self.lib.status()["gold_selected_works"],before)

    def test_incomplete_or_unapproved_fields_rejected(self):
        item=dict(SEED_GOLD[0])
        item["motifs"]=["tietoisuus", "tietoisuus"]
        with self.assertRaisesRegex(GoldenError,"duplicate motifs"):
            validate_item(item)
        item=dict(SEED_GOLD[0]);item["entry_id"]="../../secrets"
        with self.assertRaisesRegex(GoldenError,"invalid id"):
            validate_item(item)
        item=dict(SEED_GOLD[0]);item["type"]="potilastieto"
        with self.assertRaisesRegex(GoldenError,"unapproved media kind"):
            validate_item(item)
        item=dict(SEED_GOLD[0]);item["original_url"]="javascript:alert(1)"
        with self.assertRaisesRegex(GoldenError,"source URL"):
            validate_item(item)

    def test_motif_graph_is_an_explanatory_not_psychological_inference(self):
        result=self.lib.connections()
        self.assertEqual(len(result["connections"]),1)
        link=result["connections"][0]
        self.assertEqual({link["left"],link["right"]},{"pihkal","tihkal"})
        self.assertIn("tietoisuus",link["shared_curated_motifs"])
        self.assertEqual(link["status"],"tulkinnallinen_yhteys_ei_todistettu")
        self.assertFalse(link["psychiatric_inference"])
        self.assertFalse(result["member_preference_inference_without_consent"])
        self.assertFalse(result["core_memory_write"])

    def test_golden_library_plan_distinguishes_data_privacy_and_copying(self):
        p=golden_plan()
        self.assertEqual(p["canonical_items_seeded"],2)
        self.assertIn("elokuva",p["media_types_supported"])
        self.assertIn("musiikki",p["media_types_supported"])
        self.assertEqual(p["private_personal_profile"],
                         "disabled_unless_separate_granular_consent")
        self.assertFalse(p["scientific_truth_verified"])
        self.assertFalse(p["core_memory_write"])

    def test_satukomitea_has_original_distinct_personas_and_homes(self):
        p=shadow_plan()
        self.assertEqual(len(CAST),4)
        self.assertEqual({c["id"] for c in CAST},
                         {"noki","aapiskukko","pollo","kipina"})
        self.assertEqual(len(ROOMS),5)
        self.assertEqual(len(RELATIONS),4)
        self.assertIn("kujeilija",CAST[0]["archetype"])
        self.assertTrue(CAST[3]["not_a_copy_of_existing_film_character"])
        self.assertTrue(all(not c["can_override_klone"] for c in CAST))
        self.assertTrue(all(not c["autonomous_execution"] for c in CAST))
        self.assertTrue(p["privacy_policy"]["no_raw_event_log_access"])
        self.assertTrue(p["privacy_policy"]["no_real_world_pranks_or_actions"])

    def test_scene_is_deterministic_for_any_allowed_public_event(self):
        for event in SCENE_EVENTS:
            a=scene(event=event,tick=5,topic="Kultakantisten kirjat")
            b=scene(event=event,tick=5,topic="Kultakantisten kirjat")
            self.assertEqual(a,b)
            self.assertEqual(len(a["group_dialogue"]),4)
            self.assertTrue(all(x["is_fictional"] for x in a["group_dialogue"]))
            self.assertTrue(all(not x["can_execute_action"] for x in a["group_dialogue"]))
            self.assertEqual(a["model_api_calls"],0)
            self.assertEqual(a["core_memory_reads"],0)
            self.assertEqual(a["hypervisor_changes"],0)
            m=dialogue_metrics(a)
            self.assertEqual(m["distinct_personas"],4)
            self.assertFalse(m["independent_ai_agents"])
            self.assertTrue(m["fiction_marked_on_each_turn"])

    def test_reject_raw_log_secrets_and_hidden_event_channels(self):
        for kwargs in (
            {"event":"memory_event_private"},
            {"event":"user_medication_record"},
            {"event":"quiet","topic":"Bearer abc-secret"},
            {"event":"quiet","topic":"API_KEY=example"},
            {"event":"quiet","topic":"potilastieto"},
            {"event":"quiet","topic":"multi\nline"},
            {"event":"quiet","topic":"a"*101},
            {"event":"quiet","tick":-1},
            {"event":"quiet","tick":100001},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ShadowError):
                    scene(**kwargs)

    def test_shadow_virtual_time_never_creates_background_automation(self):
        a=scene(event="quiet",tick=0)
        b=scene(event="quiet",tick=10)
        self.assertNotEqual(a["characters"],b["characters"])
        self.assertNotEqual(a["deterministic_replay_sha256"],
                            b["deterministic_replay_sha256"])
        self.assertFalse(a["spontaneous_background_activity"])
        self.assertEqual(a["real_world_pranks_executed"],0)
        self.assertEqual(a["observed_private_events"],0)
        self.assertEqual(a["agent_tool_calls"],0)

    def test_satukomitea_does_not_change_golden_library(self):
        before=self.lib.status()
        for i,event in enumerate(SCENE_EVENTS):
            scene(event=event,tick=i)
        self.assertEqual(before,self.lib.status())


if __name__=="__main__":
    unittest.main()
