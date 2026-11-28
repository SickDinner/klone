import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from klone.local_lyric_archive_import import inspect_manifest, export_manifest
from klone.local_lyric_relationship_network import relationship_network


def release(i, lyrics="Kivi meri\n", status="complete", source="test", title="Same title"):
    return {"source":source,"release_id":str(i),"title":title,"status":status,"lyrics":lyrics}


class LocalLyricArchiveImportV147(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.manifest=self.root/"manifest.json"

    def write(self, rows):
        self.manifest.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":rows},
                                            ensure_ascii=False),encoding="utf-8")
        return self.manifest

    def test_identity_and_missingness(self):
        p=self.write([release(1),release(1,source="other"),
                      release(2,"Kivi meri\ntuuli","partial"),
                      release(3,None,"missing")])
        r=inspect_manifest(p)
        self.assertEqual(r["inventory"]["status_counts"],{"complete":2,"partial":1,"missing":1})
        self.assertEqual(r["inventory"]["unique_text_count"],2)
        self.assertEqual(r["inventory"]["duplicate_text_references"],1)
        self.assertEqual(r["releases"][0]["record_id"],r["releases"][1]["record_id"])
        self.assertIsNone(r["releases"][3]["record_id"])
        self.assertEqual(len(r["releases"]),4)

    def test_exact_bytes(self):
        strings=["Kivi meri\r\n","Kivi meri\n","KIVI MERI\n","Kivi meri"]
        p=self.write([release(i,s) for i,s in enumerate(strings)])
        dest=self.root/"export"
        r=export_manifest(p,dest)
        self.assertEqual(r["inventory"]["unique_text_count"],4)
        for value in strings:
            data=value.encode()
            name=hashlib.sha256(data).hexdigest()+".txt"
            self.assertEqual((dest/name).read_bytes(),data)
        self.assertEqual(json.loads((dest/"catalog.json").read_text()),r)

    def test_same_bytes_different_status(self):
        r=inspect_manifest(self.write([release(1),release(2,status="partial")]))
        self.assertEqual(r["inventory"]["unique_text_count"],1)
        self.assertEqual([x["status"] for x in r["releases"]],["complete","partial"])

    def test_invalid_status_and_content(self):
        for row in (release(1,None),release(1,"text","missing"),release(1,"[Instrumental]"),
                    release(1,"","partial"),release(1,status="unknown"),release(1,123)):
            with self.subTest(row=row):
                with self.assertRaises(ValueError):
                    inspect_manifest(self.write([row]))

    def test_duplicate_identity_and_fields(self):
        for rows in ([release(1),release(1,"different")],
                     [dict(release(1),extra=True)],[release(1,title=" ")],
                     [release(1,source="bad\nsource")]):
            with self.subTest(rows=rows):
                with self.assertRaises(ValueError):
                    inspect_manifest(self.write(rows))
        self.manifest.write_text('{"schema":"klone.lyric_import.v1","schema":"klone.lyric_import.v1","releases":[]}')
        with self.assertRaisesRegex(ValueError,"duplicate JSON key"):
            inspect_manifest(self.manifest)

    def test_limits(self):
        self.write([release(1),release(2,"other lyrics")])
        for key,value in (("MAX_RELEASES",1),("MAX_MANIFEST_BYTES",1),("MAX_UNIQUE_BYTES",1),
                          ("MAX_UNIQUE_TOKENS",1),("MAX_TOKENS",1),("MAX_LINES",0),("MAX_LINE_CHARS",1)):
            with self.subTest(key=key),patch("klone.local_lyric_archive_import."+key,value):
                with self.assertRaises(ValueError):
                    inspect_manifest(self.manifest)

    def test_read_only_replay(self):
        p=self.write([release(1,"Secret sample\n"),release(2,None,"missing")])
        original=p.read_bytes()
        r=inspect_manifest(p)
        self.assertEqual(r,inspect_manifest(p))
        self.assertEqual(r["manifest_sha256"],hashlib.sha256(original).hexdigest())
        self.assertNotIn("Secret sample",json.dumps(r))
        self.assertNotIn(str(self.root),json.dumps(r))
        self.assertEqual(list(self.root.iterdir()),[p])
        self.assertEqual(p.read_bytes(),original)

    def test_no_overwrite_and_prevalidation(self):
        p=self.write([release(1)])
        dest=self.root/"export"
        dest.mkdir()
        existing=dest/"keep.txt"
        existing.write_text("keep")
        with self.assertRaises(FileExistsError):
            export_manifest(p,dest)
        self.assertEqual(existing.read_text(),"keep")
        invalid=self.write([release(1,None)])
        other=self.root/"new"
        with self.assertRaises(ValueError):
            export_manifest(invalid,other)
        self.assertFalse(other.exists())

    def test_network_compatibility(self):
        p=self.write([release(1),release(2),release(3,"Kivi meri\nTuuli yö\n","partial"),
                      release(4,None,"missing")])
        dest=self.root/"export"
        r=export_manifest(p,dest)
        net=relationship_network([dest/t["relative_path"] for t in r["texts"]])
        self.assertEqual({x["record_id"] for x in net["records"]},{t["record_id"] for t in r["texts"]})
        self.assertEqual(net["summary"]["direct_edge_count"],1)
        self.assertEqual(net["summary"]["record_count"],2)

    def test_cli(self):
        p=self.write([release(1,None,"missing")])
        args=[sys.executable,"-m","klone.local_lyric_archive_import",str(p)]
        raw=subprocess.check_output(args)
        self.assertEqual(raw,subprocess.check_output(args))
        dest=self.root/"export"
        self.assertEqual(raw,subprocess.check_output(args+["--output-dir",str(dest)]))
        self.assertEqual(list(dest.iterdir()),[dest/"catalog.json"])
        self.write([release(1,None)])
        failed=subprocess.run(args,capture_output=True)
        self.assertEqual(failed.returncode,2)
        self.assertEqual(failed.stdout,b"")
