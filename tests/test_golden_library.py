"""KLONE Kultakantiset: provenance, rights, owner control and bounded research."""
from pathlib import Path
import copy
import sqlite3
import tempfile
import unittest

from klone.golden_library import (
    DB_NAME, MAX_ENTRIES, GoldenError, GoldenLibrary,
    SEED_GOLD, SOURCES, blueprint, validate_item,
)
from klone.golden_research_bridge import BRIDGES, research_questions


def custom_item(idx):
    return {
        "entry_id": "teos-" + str(idx),
        "title": "Omistajan erikseen valitsema teos " + str(idx),
        "author": "Tekijä ei tässä tiedossa",
        "publication_year": 2026,
        "type": "taide",
        "motifs": ["symbolit", "luovuus"],
        "owner_context": "Omistaja valitsee tämän teoksen Kultakantiseksi.",
        "original_url": "owner://no-source-link",
        "rights_note": "Vain metatiedot, oikeudet vielä tarkistettava",
        "digital_access": "metadata_only_rights_unchecked",
        "source_note": "owner_explicit_cli",
    }


class GoldenLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "golden-library"
        self.lib = GoldenLibrary(self.root)
        self.addCleanup(self.lib.db.close)

    def test_only_two_owner_requested_gold_books_seeded(self):
        entries = self.lib.catalog()
        self.assertEqual(len(entries), 2)
        self.assertEqual({x["entry_id"] for x in entries},
                         {"pihkal", "tihkal"})
        self.assertEqual({x["publication_year"] for x in entries},
                         {1991, 1997})
        self.assertTrue(all(x["selected_by_owner"] == 1 for x in entries))
        self.assertTrue(all(x["scientific_truth_verified"] == 0 for x in entries))
        self.assertTrue(all(x["fulltext_archived"] == 0 for x in entries))
        self.assertTrue(all(x["original_url"].startswith(
            "https://www.erowid.org/library/books_online/"
        ) for x in entries))
        self.assertEqual(self.lib.status()["digital_fulltexts_archived"], 0)

    def test_rights_distinguish_part_one_and_special_part_two(self):
        pi = self.lib.get("pihkal")
        ti = self.lib.get("tihkal")
        self.assertIn("Ensimmäisen osan", pi["rights_note"])
        self.assertIn("julkaisulupa", pi["rights_note"])
        self.assertIn("ei-kaupallisin", ti["rights_note"])
        self.assertEqual(pi["digital_access"],
                         "part_ii_link_only_part_i_rights_reserved")
        self.assertFalse(self.lib.status()["copyrighted_books_mirrored"])

    def test_gold_is_personal_cultural_choice_not_scientific_evidence(self):
        status = self.lib.status()
        self.assertTrue(status[
            "selected_means_personal_significance_not_scientific_authority"])
        self.assertFalse(status["user_profiler_enabled"])
        self.assertFalse(status["private_memory_read"])
        self.assertFalse(status["core_memory_write"])
        self.assertEqual(status["model_api_calls"], 0)

    def test_duplicate_seed_is_idempotent_and_does_not_overwrite_notes(self):
        before = self.lib.get("pihkal")
        self.assertFalse(self.lib.add(
            SEED_GOLD[0], selection_source=SOURCES[0], allow_seed=True))
        self.assertEqual(before, self.lib.get("pihkal"))
        self.assertEqual(self.lib.status()["explicit_selection_provenance_receipts"], 2)

    def test_full_catalog_can_still_reopen_without_seed_reinsertion(self):
        from unittest.mock import patch
        with patch("klone.golden_library.MAX_ENTRIES", 2):
            with GoldenLibrary(self.root) as db:
                self.assertEqual(db.status()["gold_selected_works"], 2)
                with self.assertRaisesRegex(GoldenError, "limit"):
                    db.add(custom_item(333), selection_source=SOURCES[1])
            with GoldenLibrary(self.root) as reopened:
                self.assertEqual(reopened.status()["gold_selected_works"], 2)

    def test_owner_confirmed_add_and_metadata_only(self):
        item = custom_item(1)
        self.assertTrue(self.lib.add(item, selection_source=SOURCES[1]))
        self.assertEqual(self.lib.get("teos-1")["motifs"],
                         ["symbolit", "luovuus"])
        self.assertEqual(self.lib.get("teos-1")["fulltext_archived"], 0)
        self.assertFalse(self.lib.add(item, selection_source=SOURCES[1]))
        self.assertEqual(self.lib.status()["gold_selected_works"], 3)
        self.assertEqual(len(self.lib.catalog(kind="taide")), 1)

    def test_owner_must_confirm_unselection_and_tombstone_survives_restart(self):
        with self.assertRaisesRegex(GoldenError, "confirm"):
            self.lib.remove("pihkal")
        self.assertTrue(self.lib.remove("pihkal", owner_confirmed=True))
        self.assertIsNone(self.lib.get("pihkal"))
        with GoldenLibrary(self.root) as reopened:
            self.assertIsNone(reopened.get("pihkal"))
            self.assertEqual(reopened.status()["gold_selected_works"], 1)
        self.assertEqual(self.lib.db.execute(
            "SELECT count(*) FROM excluded_seed_books WHERE entry_id='pihkal'"
        ).fetchone()[0], 1)
        self.assertEqual(self.lib.db.execute(
            "SELECT event_name FROM audit ORDER BY audit_id DESC LIMIT 1"
        ).fetchone()[0], "owner_unselected")

    def test_owner_can_explicitly_correct_personal_meaning_and_tags(self):
        with self.assertRaisesRegex(GoldenError, "confirm"):
            self.lib.revise("pihkal", why="Uusi oma tulkinta")
        before=self.lib.get("pihkal")
        self.assertTrue(self.lib.revise(
            "pihkal", motifs=["historia", "symbolit"],
            why="Merkitys on nyt rajattu uuteen näkökulmaan.",
            owner_confirmed=True
        ))
        now=self.lib.get("pihkal")
        self.assertEqual(now["motifs"],["historia", "symbolit"])
        self.assertIn("rajattu",now["owner_context"])
        self.assertEqual(now["title"],before["title"])
        self.assertEqual(now["added_at"],before["added_at"])
        self.assertEqual(now["fulltext_archived"],0)
        self.assertFalse(self.lib.revise(
            "pihkal", motifs=["historia", "symbolit"],
            why="Merkitys on nyt rajattu uuteen näkökulmaan.",
            owner_confirmed=True
        ))
        self.assertEqual(self.lib.db.execute(
            "SELECT event_name FROM audit ORDER BY audit_id DESC LIMIT 1"
        ).fetchone()[0], "owner_revised")
        self.assertEqual(self.lib.status()["gold_selected_works"],2)

    def test_bounded_search_only_owner_selected_metadata(self):
        before=self.lib.status()
        found=self.lib.search("PiHKAL")
        self.assertEqual(len(found["entries"]),1)
        self.assertEqual(found["entries"][0]["entry_id"],"pihkal")
        self.assertTrue(found["scope"].startswith("owner_selected"))
        self.assertFalse(found["user_profile_inferred"])
        self.assertEqual(self.lib.search("elokuva tuntematon")["entries"],[])
        with self.assertRaises(GoldenError):
            self.lib.search("x"*161)
        with self.assertRaises(GoldenError):
            self.lib.search("**")
        self.assertEqual(self.lib.status(),before)

    def test_seed_unselection_can_be_explicitly_reversed(self):
        self.assertTrue(self.lib.remove("pihkal", owner_confirmed=True))
        self.assertTrue(self.lib.add(
            SEED_GOLD[0], selection_source=SOURCES[1]))
        self.assertIsNotNone(self.lib.get("pihkal"))
        with GoldenLibrary(self.root) as reopened:
            self.assertEqual(reopened.status()["gold_selected_works"], 2)

    def test_browser_sqlite_mode_ro_rejects_mutations(self):
        with GoldenLibrary(self.root, read_only=True) as db:
            self.assertTrue(db.read_only)
            with self.assertRaises(sqlite3.OperationalError):
                db.db.execute("DELETE FROM works")
            with self.assertRaisesRegex(GoldenError, "read-only"):
                db.add(custom_item(3), selection_source=SOURCES[1])
            with self.assertRaisesRegex(GoldenError, "read-only"):
                db.remove("tihkal", owner_confirmed=True)
        self.assertEqual(self.lib.status()["gold_selected_works"], 2)

    def test_bad_source_urls_and_bad_motifs_refused(self):
        for url in [
            "javascript:alert(1)", "https://evil.example:8080/a",
            "https://evil.example:badport/a",
            "https://evil.example@proxy.example/a", "owner://private-file",
            "https://", "ftp://public.example/file",
        ]:
            with self.subTest(url=url):
                item = custom_item(5)
                item["original_url"] = url
                with self.assertRaises((GoldenError, ValueError)):
                    validate_item(item)
        item = custom_item(5)
        item["motifs"] = ["luovuus", "luovuus"]
        with self.assertRaises(GoldenError):
            validate_item(item)

    def test_unsupported_types_sql_injection_and_overlong_ids_rejected(self):
        item = custom_item(1)
        item["type"] = "diagnoosi"
        with self.assertRaises(GoldenError):
            validate_item(item)
        item = custom_item(2)
        item["entry_id"] = "x' OR 1=1 --"
        with self.assertRaises(GoldenError):
            validate_item(item)
        with self.assertRaises(GoldenError):
            self.lib.get("a;DROP TABLE works")
        self.assertEqual(self.lib.status()["gold_selected_works"], 2)

    def test_bounded_graph_shows_explanatory_not_psychological_link(self):
        graph = self.lib.connections()
        self.assertEqual(len(graph["connections"]), 1)
        edge = graph["connections"][0]
        self.assertIn("tietoisuus", edge["shared_curated_motifs"])
        self.assertTrue(edge["not_an_estimate_of_user_personality"])
        self.assertFalse(edge["psychiatric_inference"])
        self.assertFalse(graph["partial_scan"])
        self.assertFalse(graph["member_preference_inference_without_consent"])

    def test_research_bridges_are_not_unverified_primary_source_claims(self):
        packet = research_questions(self.lib, entry_id="pihkal")
        self.assertEqual(packet["work_count"], 1)
        self.assertGreaterEqual(len(packet["research_questions"]), 5)
        self.assertTrue(all(
            x["relationship"] == "editorial_hypothesis_only"
            and not x["work_content_examined"]
            and not x["narco_claim_verified"]
            for x in packet["research_questions"]
        ))
        self.assertTrue(all(x["related_narco_entry_id"].startswith(
            ("jung-", "tila-", "perhe-")
        ) for x in packet["research_questions"]))
        self.assertFalse(packet["no_inference_from_user_health_or_psychology"] is False)
        self.assertFalse(packet["core_memory_write"])

    def test_real_local_narco_lookup_is_optional_and_read_only(self):
        from klone.narco_goatia_atlas import NarcoAtlas
        narco_root=Path(self.temp.name)/"narco-goatia"
        with NarcoAtlas(narco_root) as narco:
            count_before=narco.status()["distinct_entries"]
            self.assertGreater(count_before,50)
        packet=research_questions(
            self.lib,entry_id="pihkal",narco_root=narco_root
        )
        self.assertTrue(packet["narco_atlas_installed"])
        self.assertGreater(packet["narco_reference_ids_resolved"],0)
        self.assertTrue(all(
            x["narco_indexed_locally"]
            for x in packet["research_questions"]
        ))
        self.assertTrue(packet["narco_matches_are_index_entries_not_evidence"])
        self.assertTrue(all(
            x["relationship"] == "editorial_hypothesis_only"
            for x in packet["research_questions"]
        ))
        with NarcoAtlas(narco_root,read_only=True) as db:
            self.assertEqual(db.status()["distinct_entries"],count_before)
        no_db=research_questions(
            self.lib,entry_id="pihkal",
            narco_root=Path(self.temp.name)/"absent"
        )
        self.assertFalse(no_db["narco_atlas_installed"])
        self.assertFalse((Path(self.temp.name)/"absent").exists())

    def test_research_unknown_owner_work_rejected(self):
        with self.assertRaises(GoldenError):
            research_questions(self.lib, entry_id="nonexistent")
        with self.assertRaises(GoldenError):
            research_questions(self.lib, limit=99999)

    def test_safe_pagination_and_bounded_graph_for_many_works(self):
        for i in range(305):
            self.lib.add(custom_item(i), selection_source=SOURCES[1])
        self.assertEqual(self.lib.status()["gold_selected_works"], 307)
        self.assertEqual(len(self.lib.catalog(limit=300)), 300)
        self.assertEqual(len(self.lib.catalog(limit=10, offset=300)), 7)
        self.assertIsNotNone(self.lib.get("teos-304"))
        connection = self.lib.connections(limit=8)
        self.assertTrue(connection["partial_scan"])
        self.assertTrue(connection["truncated_results"])
        self.assertLessEqual(len(connection["connections"]), 8)
        self.assertEqual(connection["scanned_work_count"], 300)
        result = research_questions(self.lib, limit=8)
        self.assertTrue(result["partial_catalog_scan"])
        self.assertEqual(result["total_selected_works"], 307)

    def test_plan_documents_owner_selection_and_no_user_profiling(self):
        plan = blueprint()
        self.assertEqual(plan["canonical_items_seeded"], 2)
        self.assertIn("elokuva", plan["media_types_supported"])
        self.assertIn("musiikki", plan["media_types_supported"])
        self.assertIn("peli", plan["media_types_supported"])
        self.assertIn("harrastus", plan["media_types_supported"])
        self.assertIn("disabled", plan["private_personal_profile"])
        self.assertFalse(plan["scientific_truth_verified"])

    def test_no_shadow_home_dependency_in_canonical_library_branch(self):
        root = Path(__file__).resolve().parents[1]
        self.assertFalse((root / "src/klone/shadow_home.py").exists())
        self.assertFalse((root / "src/klone/golden_shadow_api.py").exists())
        self.assertFalse((root / "src/klone/static/golden-shadow.html").exists())

    def test_termux_script_has_no_shadow_commands_and_valid_syntax(self):
        import shutil, subprocess
        script = Path(__file__).resolve().parents[1] / (
            "scripts/klone-golden-library-phone.sh"
        )
        text = script.read_text(encoding="utf-8")
        self.assertIn("klone.golden_library", text)
        self.assertIn("test_golden_library", text)
        self.assertNotIn("shadow_home", text)
        self.assertNotIn("OPENAI_API_KEY=", text)
        if shutil.which("bash"):
            p = subprocess.run(["bash", "-n", str(script)],
                               capture_output=True, text=True, check=False)
            self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
