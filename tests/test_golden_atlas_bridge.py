"""Read-only crosslink tests: owner-selected Gold themes -> real local Wikipedia metadata."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

from klone.golden_atlas_bridge import (
    CURATED_TITLE_HINTS, _existing_atlas, atlas_links,
)
from klone.golden_library import GoldenLibrary, GoldenError


def make_local_atlas(root):
    root.mkdir(parents=True, exist_ok=True)
    file = root / "wikipedia.sqlite3"
    db = sqlite3.connect(file)
    db.executescript("""
        CREATE TABLE articles (
            language TEXT NOT NULL, page_id INTEGER NOT NULL,
            title TEXT NOT NULL, revision_id INTEGER NOT NULL,
            revision_at TEXT NOT NULL, revision_permalink TEXT NOT NULL,
            contributors_history TEXT NOT NULL, license_name TEXT NOT NULL,
            license_url TEXT NOT NULL, truncated INTEGER NOT NULL
        );
    """)
    for lang, page, title in (
        ("fi", 101, "Tietoisuus"),
        ("en", 202, "Consciousness"),
        ("fi", 303, "Kulttuurihistoria"),
        ("en", 404, "Cultural history"),
    ):
        db.execute("""
            INSERT INTO articles VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (
            lang, page, title, 12345,
            "2026-01-03T11:00:00Z",
            "https://" + lang + ".wikipedia.org/w/index.php?oldid=12345",
            "https://" + lang + ".wikipedia.org/w/index.php?title=History&action=history",
            "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/",
            int(page == 303)
        ))
    db.commit()
    db.close()
    return file


class GoldenAtlasBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name)
        self.atlas_root = home / "knowledge-atlas"
        self.lib = GoldenLibrary(home / "golden")
        self.addCleanup(self.lib.db.close)

    def test_missing_knowledge_atlas_never_creates_db(self):
        packet = atlas_links(self.lib,atlas_root=self.atlas_root)
        self.assertFalse(packet["installed"])
        self.assertEqual(packet["matched_links"],[])
        self.assertFalse(self.atlas_root.exists())
        self.assertTrue(packet["no_database_creation"])
        self.assertFalse(packet["core_memory_read"])
        self.assertEqual(packet["model_api_calls"],0)

    def test_real_index_revision_metadata_and_copyright_breadcrumbs(self):
        file = make_local_atlas(self.atlas_root)
        before = file.read_bytes()
        packet = atlas_links(self.lib,atlas_root=self.atlas_root,limit=30)
        self.assertTrue(packet["installed"])
        self.assertGreaterEqual(packet["matched_count"], 4)
        match = packet["matched_links"][0]
        self.assertIn(match["selected_work"], ("pihkal","tihkal"))
        self.assertIn(match["curated_theme"], CURATED_TITLE_HINTS)
        self.assertEqual(match["article"]["revision_id"],12345)
        self.assertEqual(match["article"]["license_name"],"CC BY-SA 4.0")
        self.assertTrue(match["article"]["revision_url"].startswith("https://"))
        self.assertFalse(match["book_content_compared"])
        self.assertFalse(match["article_truth_verified"])
        self.assertEqual(file.read_bytes(),before)
        self.assertTrue(all("text_excerpt" not in x for x in packet["matched_links"]))

    def test_language_filter_and_limits_are_strict_and_bounded(self):
        make_local_atlas(self.atlas_root)
        finnish=atlas_links(self.lib,atlas_root=self.atlas_root,language="fi")
        self.assertTrue(finnish["matched_links"])
        self.assertTrue(all(x["article"]["language"]=="fi"
                            for x in finnish["matched_links"]))
        English=atlas_links(self.lib,atlas_root=self.atlas_root,language="en")
        self.assertTrue(all(x["article"]["language"]=="en"
                            for x in English["matched_links"]))
        short=atlas_links(self.lib,atlas_root=self.atlas_root,limit=1)
        self.assertEqual(short["matched_count"],1)
        self.assertTrue(short["truncated_results"])
        for bad in (0,-1,1000, True):
            with self.assertRaises(GoldenError):
                atlas_links(self.lib,atlas_root=self.atlas_root,limit=bad)
        with self.assertRaises(GoldenError):
            atlas_links(self.lib,atlas_root=self.atlas_root,language="ru")

    def test_owner_work_selection_is_not_silently_inferred(self):
        make_local_atlas(self.atlas_root)
        result=atlas_links(self.lib,atlas_root=self.atlas_root,
                           entry_id="pihkal")
        self.assertEqual(result["selected_work_count_scanned"],1)
        self.assertTrue(all(x["selected_work"]=="pihkal"
                            for x in result["matched_links"]))
        with self.assertRaisesRegex(GoldenError,"unknown"):
            atlas_links(self.lib,atlas_root=self.atlas_root,
                        entry_id="unselected-work")

    def test_actual_sqlite_connection_is_read_only(self):
        make_local_atlas(self.atlas_root)
        db=_existing_atlas(self.atlas_root)
        self.assertIsNotNone(db)
        try:
            self.assertEqual(db.execute(
                "PRAGMA query_only"
            ).fetchone()[0],1)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM articles")
        finally:
            db.close()

    def test_corrupted_existing_wikipedia_is_not_rebuilt(self):
        self.atlas_root.mkdir(parents=True)
        file=self.atlas_root/"wikipedia.sqlite3"
        file.write_bytes(b"not-a-real-sqlite-database")
        before=file.read_bytes()
        with self.assertRaisesRegex(GoldenError,"unreadable"):
            atlas_links(self.lib,atlas_root=self.atlas_root)
        self.assertEqual(file.read_bytes(),before)

    def test_bad_preexisting_database_is_rejected_not_reinitialized(self):
        self.atlas_root.mkdir(parents=True)
        file=self.atlas_root/"wikipedia.sqlite3"
        db=sqlite3.connect(file)
        db.execute("CREATE TABLE unrelated(note TEXT)")
        db.close()
        before=file.read_bytes()
        with self.assertRaisesRegex(GoldenError,"lacks article table"):
            atlas_links(self.lib,atlas_root=self.atlas_root)
        self.assertEqual(file.read_bytes(),before)


if __name__=="__main__":
    unittest.main()
