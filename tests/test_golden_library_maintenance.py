"""KLONE Gold owner backup and read-only health integrity tests."""
from pathlib import Path
import json
import os
import stat
import tempfile
import unittest

from klone.golden_library import GoldenLibrary, GoldenError
from klone.golden_library_maintenance import (
    health, snapshot_payload, export_snapshot, verify_snapshot,
)


class GoldenMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home=Path(self.temp.name)
        self.root=home/"gold"
        self.path=home/"snapshot.json"
        with GoldenLibrary(self.root):
            pass

    def test_sqlite_health_uses_real_read_only_database(self):
        with GoldenLibrary(self.root,read_only=True) as db:
            report=health(db)
        self.assertTrue(report["sqlite_quick_check_ok"])
        self.assertEqual(report["selected_works"],2)
        self.assertEqual(report["selection_and_revision_audit_events"],2)
        self.assertTrue(report["read_only"])
        self.assertFalse(report["factual_truth_verified"])
        self.assertFalse(report["core_memory_write"])
        self.assertEqual(report["model_api_calls"],0)

    def test_redacted_export_with_owner_confirmation_and_verified_checksum(self):
        with GoldenLibrary(self.root,read_only=True) as db:
            with self.assertRaisesRegex(GoldenError,"owner must authorize"):
                export_snapshot(db,self.path)
            result=export_snapshot(db,self.path,owner_confirmed=True)
        self.assertTrue(self.path.is_file())
        self.assertFalse(result["private_owner_notes_included"])
        if os.name=="posix":
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode),0o600)
        content=self.path.read_text(encoding="utf-8")
        self.assertIn("[redacted:",content)
        self.assertNotIn("Omistajan Kultakantiseksi nimeämä",content)
        check=verify_snapshot(self.path)
        self.assertTrue(check["hash_matches"])
        self.assertTrue(check["local_integrity_only_not_authenticity_or_truth"])
        self.assertTrue(check["no_import_performed"])
        self.assertFalse(check["core_memory_write"])

    def test_private_export_requires_separate_owner_choice(self):
        with GoldenLibrary(self.root,read_only=True) as db:
            result=export_snapshot(
                db,self.path,owner_confirmed=True,
                include_personal_notes=True
            )
        self.assertTrue(result["private_owner_notes_included"])
        content=self.path.read_text(encoding="utf-8")
        self.assertIn("Omistajan Kultakantiseksi nimeämä",content)
        self.assertTrue(verify_snapshot(self.path)["hash_matches"])

    def test_export_never_overwrites_or_writes_to_missing_parent(self):
        self.path.write_text("owner existing data",encoding="utf-8")
        with GoldenLibrary(self.root,read_only=True) as db:
            with self.assertRaisesRegex(GoldenError,"overwrite forbidden"):
                export_snapshot(db,self.path,owner_confirmed=True)
            with self.assertRaisesRegex(GoldenError,"directory must already exist"):
                export_snapshot(
                    db,self.root/"missing-dir"/"snapshot.json",
                    owner_confirmed=True
                )
        self.assertEqual(self.path.read_text(encoding="utf-8"),
                         "owner existing data")

    def test_hash_detects_tampered_bibliographic_metadata(self):
        with GoldenLibrary(self.root,read_only=True) as db:
            export_snapshot(db,self.path,owner_confirmed=True)
        obj=json.loads(self.path.read_text(encoding="utf-8"))
        obj["manifest"]["entries"][0]["title"]="Forged work"
        self.path.write_text(json.dumps(obj),encoding="utf-8")
        packet=verify_snapshot(self.path)
        self.assertFalse(packet["hash_matches"])
        self.assertTrue(packet["local_integrity_only_not_authenticity_or_truth"])

    def test_retracted_gold_book_is_not_reexported_or_reseeded(self):
        with GoldenLibrary(self.root) as db:
            self.assertTrue(db.remove("pihkal",owner_confirmed=True))
        with GoldenLibrary(self.root,read_only=True) as db:
            snap,digest=snapshot_payload(db)
            self.assertEqual(snap["entry_count"],1)
            self.assertEqual(snap["entries"][0]["entry_id"],"tihkal")
        with GoldenLibrary(self.root) as reopened:
            self.assertIsNone(reopened.get("pihkal"))

    def test_no_database_creation_during_maintenance_verification(self):
        missing=Path(self.temp.name)/"missing-snapshot.json"
        with self.assertRaisesRegex(GoldenError,"absent"):
            verify_snapshot(missing)
        self.assertFalse(missing.exists())
        untouched=Path(self.temp.name)/"empty"
        with self.assertRaisesRegex(GoldenError,"has not been initialized"):
            GoldenLibrary(untouched,read_only=True)
        self.assertFalse(untouched.exists())


if __name__=="__main__":
    unittest.main()
