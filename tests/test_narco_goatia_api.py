"""Narco Goatia read-only FastAPI and Mission Control tests."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from klone.narco_goatia_atlas import NarcoAtlas
from klone.narco_goatia_api import router


class NarcoGoatiaApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"narco-goatia"
        app=FastAPI()
        app.include_router(router)
        self.client=TestClient(app)
        self.addCleanup(self.client.close)

    def test_api_status_before_initialization_has_no_side_effects(self):
        with patch("klone.narco_goatia_api.DEFAULT_ROOT",self.root):
            result=self.client.get("/api/narco-goatia/status")
        self.assertEqual(result.status_code,200)
        self.assertFalse(result.json()["installed"])
        self.assertEqual(result.json()["distinct_entries"],0)
        self.assertFalse((self.root/"narco_goatia.sqlite3").exists())

    def test_public_plan_and_licensing_registry_open_without_atlas(self):
        p=self.client.get("/api/narco-goatia/plan")
        self.assertEqual(p.status_code,200)
        self.assertEqual(p.json()["jung_concepts"],14)
        src=self.client.get("/api/narco-goatia/sources")
        self.assertEqual(src.status_code,200)
        erowid=next(v for v in src.json()["sources"] if v["id"]=="erowid")
        self.assertEqual(erowid["collector"],"manual_links_only")
        self.assertIn("permission_required",erowid["rights"])
        self.assertFalse(src.json()["erowid_experience_scraping"])

    def test_original_research_book_outline_endpoint_is_not_a_fake_full_book(self):
        r=self.client.get("/api/narco-goatia/book")
        self.assertEqual(r.status_code,200)
        data=r.json()
        self.assertEqual(data["volume_count"],12)
        self.assertEqual(data["chapter_count"],96)
        self.assertEqual(data["chapters_written"],0)
        self.assertFalse(data["licensed_source_fulltext_included"])

    def test_full_mission_control_registers_narco_routes_and_static_page(self):
        from klone.main import create_app
        app=create_app()
        paths={getattr(route,"path",None) for route in app.routes}
        self.assertIn("/narco-goatia",paths)
        self.assertIn("/api/narco-goatia/status",paths)
        self.assertIn("/api/narco-goatia/compare",paths)
        self.assertIn("/api/knowledge-atlas/status",paths)
        self.assertIn("/council72",paths)

    def test_initialized_api_uses_real_sqlite_read_only_connection(self):
        import sqlite3
        with NarcoAtlas(self.root) as db:
            before=db.status()["distinct_entries"]
        with NarcoAtlas(self.root,read_only=True) as db:
            self.assertTrue(db.read_only)
            self.assertEqual(db.status()["distinct_entries"],before)
            with self.assertRaises(sqlite3.OperationalError):
                db.db.execute(
                    "INSERT INTO activity(event,outcome,timestamp) "
                    "VALUES('unapproved','should-fail','2026-01-01')"
                )
        with patch("klone.narco_goatia_api.DEFAULT_ROOT",self.root):
            self.assertEqual(
                self.client.get("/api/narco-goatia/status").json()[
                    "distinct_entries"
                ],before
            )
            self.assertEqual(
                self.client.get("/api/narco-goatia/jung").status_code,200
            )

    def test_jung_and_research_usable_in_finnish(self):
        with NarcoAtlas(self.root) as atlas:
            self.assertGreater(atlas.status()["distinct_entries"],50)
        with patch("klone.narco_goatia_api.DEFAULT_ROOT",self.root):
            jung=self.client.get("/api/narco-goatia/jung")
            self.assertEqual(jung.status_code,200)
            self.assertEqual(len(jung.json()["entries"]),14)
            s=self.client.get("/api/narco-goatia/search",
                              params={"q":"arkkityyppi","kind":"jung_kasite"})
            self.assertEqual(s.status_code,200)
            self.assertTrue(s.json()["results"])
            catalog=self.client.get(
                "/api/narco-goatia/catalog",
                params={"kind":"tutkimus","limit":40}
            )
            self.assertEqual(catalog.status_code,200)
            self.assertGreater(len(catalog.json()["entries"]),2)

    def test_readonly_side_by_side_comparison_requires_two_existing_entries(self):
        with NarcoAtlas(self.root):
            pass
        with patch("klone.narco_goatia_api.DEFAULT_ROOT",self.root):
            result=self.client.get(
                "/api/narco-goatia/compare",
                params={"ids":"aine-lsd,jung-arkkityyppi"}
            )
            self.assertEqual(result.status_code,200)
            self.assertEqual(len(result.json()["items"]),2)
            self.assertFalse(result.json()["scientific_truth_verified"])
            self.assertFalse(result.json()["memory_write"])
            self.assertEqual(self.client.get(
                "/api/narco-goatia/compare",params={"ids":"aine-lsd,missing-entry"}
            ).status_code,404)
            self.assertEqual(self.client.get(
                "/api/narco-goatia/compare",params={"ids":"aine-lsd,aine-lsd"}
            ).status_code,400)

    def test_source_data_is_not_treated_as_jung_neurobiology(self):
        with NarcoAtlas(self.root):
            pass
        with patch("klone.narco_goatia_api.DEFAULT_ROOT",self.root):
            r=self.client.get(
                "/api/narco-goatia/council/9",
                params={"q":"Varjo"}
            )
            self.assertEqual(r.status_code,200)
            d=r.json()
            self.assertEqual(len(d["members"]),8)
            self.assertTrue(d["jung_concepts_are_interpretations_not_neuroscience_proofs"])
            self.assertFalse(d["private_psychiatric_or_drug_logs_read"])
            self.assertFalse(d["memory_write"])
            self.assertEqual(self.client.get(
                "/api/narco-goatia/council/10",params={"q":"Varjo"}
            ).status_code,400)

    def test_invalid_queries_and_filters_rejected(self):
        with NarcoAtlas(self.root):
            pass
        with patch("klone.narco_goatia_api.DEFAULT_ROOT",self.root):
            self.assertEqual(self.client.get(
                "/api/narco-goatia/search",params={"q":"a"}
            ).status_code,422)
            self.assertEqual(self.client.get(
                "/api/narco-goatia/search",
                params={"q":"hallusinaatio","kind":"unknown"}
            ).status_code,400)
            self.assertEqual(self.client.get(
                "/api/narco-goatia/catalog",
                params={"kind":"unknown"}
            ).status_code,400)
            self.assertEqual(self.client.get(
                "/api/narco-goatia/entry/not-found"
            ).status_code,404)

    def test_static_ui_does_not_execute_external_wiki_code(self):
        base=Path(__file__).resolve().parents[1]/"src/klone/static"
        html=(base/"narco-goatia.html").read_text(encoding="utf-8")
        js=(base/"narco-goatia-view.js").read_text(encoding="utf-8")
        self.assertIn("Content-Security-Policy",html)
        self.assertIn("connect-src 'self'",html)
        self.assertIn("textContent",js)
        self.assertNotIn(".innerHTML",js)
        self.assertIn("/api/narco-goatia/search",js)
        self.assertIn("C. G. Jung",html)


if __name__=="__main__":
    unittest.main()
