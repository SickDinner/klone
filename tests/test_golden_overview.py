"""KLONE Gold owner-selected library multi-corpus readiness never creates missing DBs."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

from klone.golden_library import GoldenLibrary
from klone.golden_overview import overview
from klone.narco_goatia_atlas import NarcoAtlas


class GoldenOverviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home=Path(self.temp.name)
        self.atlas=home/"atlas"
        self.narco=home/"narco"
        self.lib=GoldenLibrary(home/"golden")
        self.addCleanup(self.lib.db.close)

    def test_missing_external_databases_are_zero_not_fictional_downloads(self):
        r=overview(self.lib,atlas_root=self.atlas,narco_root=self.narco)
        self.assertEqual(r["owner_selected_gold_works"],2)
        self.assertFalse(r["knowledge_atlas"]["installed"])
        self.assertFalse(r["narco_goatia"]["installed"])
        self.assertEqual(r["knowledge_atlas"]["distinct_articles"],0)
        self.assertEqual(r["narco_goatia"]["distinct_concepts"],0)
        self.assertFalse(self.atlas.exists())
        self.assertFalse(self.narco.exists())
        self.assertFalse(r["automatic_data_collection_triggered"])
        self.assertFalse(r["personal_psychological_profile_created"])

    def test_only_real_installed_wikipedia_and_narco_counts(self):
        self.atlas.mkdir()
        with sqlite3.connect(self.atlas/"wikipedia.sqlite3") as db:
            db.executescript("""
                CREATE TABLE articles (
                  language TEXT, title TEXT, page_id INTEGER);
                INSERT INTO articles VALUES('fi','Matematiikka',100);
                INSERT INTO articles VALUES('en','Mathematics',200);
            """)
        with NarcoAtlas(self.narco) as db:
            n=db.status()["distinct_entries"]
            self.assertGreater(n,50)
        r=overview(self.lib,atlas_root=self.atlas,narco_root=self.narco)
        self.assertTrue(r["knowledge_atlas"]["installed"])
        self.assertEqual(r["knowledge_atlas"]["distinct_articles"],2)
        self.assertEqual(r["knowledge_atlas"]["languages"],{"fi":1,"en":1})
        self.assertTrue(r["narco_goatia"]["installed"])
        self.assertEqual(r["narco_goatia"]["distinct_concepts"],n)
        self.assertFalse(r["status_is_not_scientific_validation"] is False)
        self.assertFalse(r["narco_goatia"]["erowid_fulltext_mirrored"])
        self.assertFalse(r["core_memory_read"])
        self.assertFalse(r["core_memory_write"])
        self.assertEqual(r["model_api_calls"],0)


if __name__=="__main__":
    unittest.main()
