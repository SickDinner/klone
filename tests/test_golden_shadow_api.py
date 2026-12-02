"""KLONE Golden Library and fictional Satukomitea FastAPI contract tests."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from klone.golden_library import GoldenLibrary
from klone.golden_shadow_api import router


class GoldenShadowApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"golden"
        app=FastAPI()
        app.include_router(router)
        self.client=TestClient(app)
        self.addCleanup(self.client.close)

    def test_api_uninitialized_does_not_create_database(self):
        with patch("klone.golden_shadow_api.DEFAULT_ROOT",self.root):
            status=self.client.get("/api/golden-shadow/status")
            catalog=self.client.get("/api/golden-shadow/library/catalog")
        self.assertEqual(status.status_code,200)
        self.assertFalse(status.json()["golden"]["installed"])
        self.assertEqual(status.json()["golden"]["gold_selected_works"],0)
        self.assertEqual(catalog.status_code,404)
        self.assertFalse(self.root.exists())

    def test_remote_clients_cannot_enumerate_owner_gold_preferences(self):
        with GoldenLibrary(self.root):
            pass
        remote_app=FastAPI()
        remote_app.include_router(router)
        # Starlette's ASGI transport permits an explicit simulated TCP peer.
        with TestClient(remote_app, client=("203.0.113.91", 45678)) as remote:
            with patch("klone.golden_shadow_api.DEFAULT_ROOT",self.root):
                for uri in (
                    "/api/golden-shadow/status",
                    "/api/golden-shadow/library/catalog",
                    "/api/golden-shadow/library/connections",
                ):
                    self.assertEqual(remote.get(uri).status_code,403)
                # Fictitious cast is public, personal cultural choices are not.
                self.assertEqual(
                    remote.get("/api/golden-shadow/shadow/cast").status_code,200
                )

    def test_owner_gold_book_catalog_and_connections_readonly(self):
        with GoldenLibrary(self.root) as db:
            before=db.status()
        with patch("klone.golden_shadow_api.DEFAULT_ROOT",self.root):
            catalog=self.client.get("/api/golden-shadow/library/catalog")
            graph=self.client.get("/api/golden-shadow/library/connections")
            status=self.client.get("/api/golden-shadow/status")
        self.assertEqual(catalog.status_code,200)
        self.assertEqual(len(catalog.json()["entries"]),2)
        self.assertEqual(graph.status_code,200)
        self.assertEqual(len(graph.json()["connections"]),1)
        self.assertTrue(catalog.json()["owner_selected_not_scientific_evidence"])
        self.assertTrue(status.json()["golden"]["installed"])
        with GoldenLibrary(self.root,read_only=True) as db:
            self.assertEqual(db.status(),before)

    def test_bounded_bad_category_and_filters_rejected(self):
        with GoldenLibrary(self.root):
            pass
        with patch("klone.golden_shadow_api.DEFAULT_ROOT",self.root):
            r=self.client.get(
                "/api/golden-shadow/library/catalog",
                params={"kind":"private-health"}
            )
            self.assertEqual(r.status_code,400)
            r=self.client.get(
                "/api/golden-shadow/library/catalog",
                params={"limit":9000}
            )
            self.assertEqual(r.status_code,422)

    def test_satukomitea_plan_and_cast_never_read_private_core(self):
        p=self.client.get("/api/golden-shadow/plan")
        self.assertEqual(p.status_code,200)
        rights=p.json()["fictional_sandbox"]["privacy_policy"]
        self.assertTrue(rights["no_private_core_memory_access"])
        self.assertTrue(rights["no_covert_personality_profile"])
        self.assertTrue(rights["no_llm_api_calls"])
        self.assertFalse(p.json()["golden_library"]["core_memory_write"])
        cast=self.client.get("/api/golden-shadow/shadow/cast")
        self.assertEqual(cast.status_code,200)
        self.assertEqual(len(cast.json()["characters"]),4)
        self.assertFalse(cast.json()["can_execute_actions"])

    def test_synthetic_scene_requires_allowlisted_public_event(self):
        correct=self.client.get(
            "/api/golden-shadow/shadow/scene",
            params={"event":"golden_shelf_updated","tick":3,
                    "topic":"PiHKAL ja TiHKAL"}
        )
        self.assertEqual(correct.status_code,200)
        response=correct.json()
        self.assertEqual(response["topic_label"],"PiHKAL ja TiHKAL")
        self.assertEqual(len(response["group_dialogue"]),4)
        self.assertEqual(response["core_memory_writes"],0)
        self.assertEqual(response["agent_tool_calls"],0)
        self.assertEqual(response["dialogue_metrics"]["distinct_personas"],4)
        bad=self.client.get("/api/golden-shadow/shadow/scene",
                            params={"event":"private_logs","tick":5})
        self.assertEqual(bad.status_code,400)
        secret=self.client.get("/api/golden-shadow/shadow/scene",
                              params={"topic":"password: secret"})
        self.assertEqual(secret.status_code,400)
        huge=self.client.get("/api/golden-shadow/shadow/scene",
                            params={"tick":200000})
        self.assertEqual(huge.status_code,422)

    def test_static_ui_is_nonexecuting_and_no_raw_html_injection(self):
        root=Path(__file__).resolve().parents[1]
        html=(root/"src/klone/static/golden-shadow.html").read_text(
            encoding="utf-8"
        )
        script=(root/"src/klone/static/golden-shadow-view.js").read_text(
            encoding="utf-8"
        )
        self.assertIn("Content-Security-Policy",html)
        self.assertIn("connect-src 'self'",html)
        self.assertIn("prefers-reduced-motion",html)
        self.assertIn("textContent",script)
        self.assertNotIn(".innerHTML",script)
        self.assertIn("/api/golden-shadow/shadow/scene",script)
        self.assertIn("KUMMITUKSENI",html)
        self.assertIn("Kultakantiset",html)

    def test_full_mission_control_registers_gold_shadow_routes(self):
        from klone.main import create_app
        app=create_app()
        paths={getattr(route,"path",None) for route in app.routes}
        self.assertIn("/golden-shadow",paths)
        self.assertIn("/api/golden-shadow/status",paths)
        self.assertIn("/api/golden-shadow/shadow/scene",paths)
        self.assertIn("/api/narco-goatia/status",paths)
        self.assertIn("/api/knowledge-atlas/status",paths)


if __name__=="__main__":
    unittest.main()
