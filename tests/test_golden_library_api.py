"""KLONE Kultakantiset: local-only GET API and full Mission Control integration."""
from pathlib import Path
import tempfile
import sqlite3
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from klone.golden_library import GoldenLibrary
from klone.golden_library_api import router


class GoldenLibraryApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "golden-library"
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_api_uninitialized_no_database_created_by_get(self):
        with patch("klone.golden_library_api.DEFAULT_ROOT", self.root):
            status = self.client.get("/api/golden-library/status")
            catalog = self.client.get("/api/golden-library/catalog")
        self.assertEqual(status.status_code, 200)
        self.assertFalse(status.json()["installed"])
        self.assertEqual(status.json()["gold_selected_works"], 0)
        self.assertEqual(catalog.status_code, 404)
        self.assertFalse(self.root.exists())

    def test_local_owner_catalog_and_copyright_disclosure(self):
        with GoldenLibrary(self.root) as db:
            original = db.status()
        with patch("klone.golden_library_api.DEFAULT_ROOT", self.root):
            status = self.client.get("/api/golden-library/status")
            catalog = self.client.get("/api/golden-library/catalog")
            graph = self.client.get("/api/golden-library/connections")
        self.assertTrue(status.json()["installed"])
        self.assertEqual(catalog.status_code, 200)
        self.assertEqual(graph.status_code, 200)
        self.assertEqual(len(catalog.json()["entries"]), 2)
        self.assertTrue(catalog.json()["owner_selected_not_scientific_evidence"])
        self.assertFalse(catalog.json()["copyrighted_fulltext_archived"])
        self.assertFalse(graph.json()["member_preference_inference_without_consent"])
        with GoldenLibrary(self.root, read_only=True) as db:
            self.assertEqual(db.status(), original)

    def test_remote_clients_cannot_enumerate_owner_selected_media(self):
        with GoldenLibrary(self.root):
            pass
        remote_app = FastAPI()
        remote_app.include_router(router)
        with TestClient(remote_app, client=("203.0.113.91", 45678)) as remote:
            with patch("klone.golden_library_api.DEFAULT_ROOT", self.root):
                for uri in (
                    "/api/golden-library/status",
                    "/api/golden-library/catalog",
                    "/api/golden-library/connections",
                    "/api/golden-library/research",
                    "/api/golden-library/atlas",
                    "/api/golden-library/search",
                    "/api/golden-library/health",
                    "/api/golden-library/overview",
                    "/api/golden-library/entry/pihkal",
                ):
                    self.assertEqual(remote.get(uri).status_code, 403, uri)
                self.assertEqual(
                    remote.get("/api/golden-library/plan").status_code, 403
                )

    def test_local_knowledge_atlas_metadata_links_without_writes(self):
        from klone.golden_atlas_bridge import atlas_links
        atlas_root=Path(self.temp.name)/"atlas"
        atlas_root.mkdir()
        connection=sqlite3.connect(atlas_root/"wikipedia.sqlite3")
        connection.execute("""
            CREATE TABLE articles (
                language TEXT, page_id INTEGER, title TEXT,
                revision_id INTEGER, revision_at TEXT,
                revision_permalink TEXT, contributors_history TEXT,
                license_name TEXT, license_url TEXT, truncated INTEGER)
        """)
        connection.execute("""
            INSERT INTO articles VALUES (?,?,?,?,?,?,?,?,?,?)
        """,(
            "fi",31,"Tietoisuus",31001,"2026-02-01T10:00:00Z",
            "https://fi.wikipedia.org/w/index.php?oldid=31001",
            "https://fi.wikipedia.org/w/index.php?title=Tietoisuus&action=history",
            "CC BY-SA 4.0","https://creativecommons.org/licenses/by-sa/4.0/",0
        ))
        connection.commit()
        connection.close()
        with GoldenLibrary(self.root):
            pass
        with patch("klone.golden_library_api.DEFAULT_ROOT",self.root):
            with patch("klone.golden_atlas_bridge.DEFAULT_ATLAS_ROOT",atlas_root):
                packet=self.client.get("/api/golden-library/atlas",
                                       params={"entry_id":"pihkal","language":"fi"})
                self.assertEqual(packet.status_code,200)
                data=packet.json()
                self.assertTrue(data["installed"])
                self.assertEqual(data["matched_links"][0]["article"]["page_id"],31)
                self.assertEqual(data["model_api_calls"],0)
                self.assertFalse(data["article_truth_verified"] if "article_truth_verified" in data
                                 else data["matched_links"][0]["article_truth_verified"])
                with self.assertRaises(sqlite3.OperationalError):
                    ro=sqlite3.connect(
                        "file:"+str(atlas_root/"wikipedia.sqlite3")+"?mode=ro",uri=True
                    )
                    try:
                        ro.execute("DELETE FROM articles")
                    finally:
                        ro.close()
                self.assertEqual(self.client.get(
                    "/api/golden-library/atlas",params={"language":"xx"}
                ).status_code,400)
                self.assertEqual(self.client.get(
                    "/api/golden-library/atlas",params={"limit":9000}
                ).status_code,422)

    def test_finnish_research_questions_link_to_narco_without_llm_call(self):
        with GoldenLibrary(self.root):
            pass
        with patch("klone.golden_library_api.DEFAULT_ROOT", self.root):
            r = self.client.get(
                "/api/golden-library/research",
                params={"entry_id":"tihkal", "limit":20}
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["work_count"], 1)
        self.assertGreater(len(r.json()["research_questions"]), 4)
        self.assertTrue(all(
            x["selected_work"] == "tihkal"
            for x in r.json()["research_questions"]
        ))
        self.assertEqual(r.json()["model_api_calls"], 0)
        self.assertFalse(r.json()["no_automatic_experiment_executed"] is False)

    def test_unknown_work_and_query_limits_are_rejected(self):
        with GoldenLibrary(self.root):
            pass
        with patch("klone.golden_library_api.DEFAULT_ROOT", self.root):
            self.assertEqual(self.client.get(
                "/api/golden-library/entry/missing"
            ).status_code, 404)
            self.assertEqual(self.client.get(
                "/api/golden-library/research",
                params={"entry_id":"missing"}
            ).status_code, 400)
            self.assertEqual(self.client.get(
                "/api/golden-library/catalog",
                params={"kind":"terveystieto"}
            ).status_code, 400)
            self.assertEqual(self.client.get(
                "/api/golden-library/catalog",
                params={"offset":25000}
            ).status_code, 422)
            self.assertEqual(self.client.get(
                "/api/golden-library/connections",
                params={"limit":9000}
            ).status_code, 422)
            self.assertEqual(self.client.get(
                "/api/golden-library/entry/x%27%20OR%201%3D1"
            ).status_code, 400)

    def test_multilibrary_overview_uses_existing_source_databases_only(self):
        with GoldenLibrary(self.root):
            pass
        absent_root=Path(self.temp.name)/"not-installed-atlas"
        absent_narco=Path(self.temp.name)/"not-installed-narco"
        with patch("klone.golden_library_api.DEFAULT_ROOT",self.root):
            with patch("klone.golden_overview.Path") as unused:
                pass  # The source roots are patched through the function itself below.
            from klone.golden_overview import overview
            from klone.golden_library_api import get_overview
            with patch("klone.golden_library_api.overview",
                       side_effect=lambda db: overview(
                           db,atlas_root=absent_root,narco_root=absent_narco)):
                r=self.client.get("/api/golden-library/overview")
        self.assertEqual(r.status_code,200)
        result=r.json()
        self.assertEqual(result["owner_selected_gold_works"],2)
        self.assertFalse(result["knowledge_atlas"]["installed"])
        self.assertFalse(result["narco_goatia"]["installed"])
        self.assertFalse(absent_root.exists())
        self.assertFalse(absent_narco.exists())
        self.assertEqual(result["model_api_calls"],0)

    def test_health_read_only_local_check_with_explicit_ui_action(self):
        with GoldenLibrary(self.root):
            pass
        with patch("klone.golden_library_api.DEFAULT_ROOT",self.root):
            result=self.client.get("/api/golden-library/health")
        self.assertEqual(result.status_code,200)
        report=result.json()
        self.assertTrue(report["sqlite_quick_check_ok"])
        self.assertEqual(report["selected_works"],2)
        self.assertTrue(report["read_only"])
        self.assertFalse(report["factual_truth_verified"])
        self.assertEqual(report["model_api_calls"],0)

    def test_local_metadata_search_and_injection_safety(self):
        with GoldenLibrary(self.root):
            pass
        with patch("klone.golden_library_api.DEFAULT_ROOT",self.root):
            r=self.client.get("/api/golden-library/search",
                              params={"q":"PiHKAL"})
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["entries"][0]["entry_id"],"pihkal")
            self.assertFalse(r.json()["user_profile_inferred"])
            self.assertEqual(self.client.get(
                "/api/golden-library/search",params={"q":"a"}
            ).status_code,422)
            self.assertEqual(self.client.get(
                "/api/golden-library/search",
                params={"q":"' DROP TABLE works --"}
            ).json()["entries"],[])
            self.assertEqual(self.client.get(
                "/api/golden-library/catalog"
            ).status_code,200)

    def test_status_counts_and_bibliographic_entry_return_only_retrieval(self):
        with GoldenLibrary(self.root):
            pass
        with patch("klone.golden_library_api.DEFAULT_ROOT", self.root):
            item = self.client.get("/api/golden-library/entry/pihkal")
        self.assertEqual(item.status_code, 200)
        self.assertEqual(item.json()["entry"]["title"],
                         "PiHKAL: A Chemical Love Story")
        self.assertFalse(item.json()["core_memory_write"])
        self.assertEqual(item.json()["model_api_calls"], 0)

    def test_full_mission_control_registers_gold_without_character_routes(self):
        from klone.main import create_app
        app = create_app()
        paths = {getattr(route, "path", None) for route in app.routes}
        self.assertIn("/golden-library", paths)
        self.assertIn("/api/golden-library/catalog", paths)
        self.assertIn("/api/golden-library/search", paths)
        self.assertIn("/api/golden-library/research", paths)
        self.assertIn("/api/golden-library/atlas", paths)
        self.assertIn("/api/golden-library/health", paths)
        self.assertIn("/api/golden-library/overview", paths)
        self.assertIn("/narco-goatia", paths)
        self.assertIn("/api/narco-goatia/status", paths)
        self.assertNotIn("/golden-shadow", paths)
        self.assertNotIn("/api/golden-shadow/shadow/scene", paths)

    def test_static_ui_is_read_only_without_injection_or_shadow_logic(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "src/klone/static/golden-library.html").read_text(
            encoding="utf-8"
        )
        js = (root / "src/klone/static/golden-library-view.js").read_text(
            encoding="utf-8"
        )
        self.assertIn("Content-Security-Policy", html)
        self.assertIn("connect-src 'self'", html)
        self.assertIn("KULTA", html)
        self.assertIn("/api/golden-library/research", js)
        self.assertIn("/api/golden-library/atlas", js)
        self.assertIn("/api/golden-library/health", js)
        self.assertIn("textContent", js)
        self.assertNotIn(".innerHTML", js)
        self.assertNotIn("shadow_home", js)
        self.assertNotIn("Satukomitea", html)


if __name__ == "__main__":
    unittest.main()
