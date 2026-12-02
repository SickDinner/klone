"""KLONE Kultakantiset: local-only GET API and full Mission Control integration."""
from pathlib import Path
import tempfile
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
                    "/api/golden-library/search",
                    "/api/golden-library/entry/pihkal",
                ):
                    self.assertEqual(remote.get(uri).status_code, 403, uri)
                self.assertEqual(
                    remote.get("/api/golden-library/plan").status_code, 403
                )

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
        self.assertIn("textContent", js)
        self.assertNotIn(".innerHTML", js)
        self.assertNotIn("shadow_home", js)
        self.assertNotIn("Satukomitea", html)


if __name__ == "__main__":
    unittest.main()
