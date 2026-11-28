import json
import re
from html import unescape
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from io import StringIO

from klone import local_creative_research_studio as studio
from klone.local_lyric_archive_import import _prepare, _json
from klone.local_lyric_research_profiles import _assemble
from klone.local_lyric_word_relations import _from_prepared as relations
from klone.local_lyric_version_discovery import _from_prepared as versions
from klone.local_lyric_style_study import _study as style
from klone.local_lyric_written_rhythm import _from_prepared as rhythm
from klone.local_lyric_evidence_review import _review as evidence
from klone.local_literary_observatory import _digest


class CreativeStudioV168(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.manifest=self.root/"manifest.json"
        self.paths={k:self.root/(k+".json") for k in studio.SCHEMAS}
        self.generate(["salainen maa\nkissa","salainen maa\nkissa\nkoira",
                       "salainen maa\nkissa","rakkautta meri",None])

    def generate(self,texts):
        self.manifest.write_text(_json({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"<script>private-title</script>",
             "status":"missing" if t is None else "partial","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")
        c,o=_prepare(self.manifest)
        reports={"profiles":_assemble(c,o,include_metadata=False),
                 "relations":relations(c,o,limit=100),
                 "versions":versions(c,o),"style":style(c,o),
                 "rhythm":rhythm(c,o),"evidence":evidence(c,o)}
        for k,r in reports.items():
            self.paths[k].write_text(_json(r),encoding="utf-8")

    def build(self,**kwargs):
        return studio.build_studio(self.manifest,self.paths,**kwargs)

    def mutate(self,key,fn):
        r=json.loads(self.paths[key].read_text())
        fn(r)
        self.paths[key].write_text(_json(r),encoding="utf-8")

    def test_navigation_and_profiles(self):
        doc=self.build()
        ids=re.findall(r"<(?:section|article) id='([^']+)'",doc)
        self.assertEqual(len(ids),12)
        self.assertEqual(len(set(ids)),12)
        self.assertTrue(set(re.findall(r"href='#([^']+)'",doc))<=set(ids))
        self.assertEqual(doc.count("<article id='text-"),3)
        self.assertIn("KLONE V16.8",doc)
        self.assertIn("Julkaisuindeksi",doc)
        self.assertIn("default-src 'none'",doc)

    def test_receipt(self):
        doc=self.build()
        r=json.loads(unescape(re.search(r"<pre>(.*?)</pre>",doc,re.S).group(1)))
        self.assertEqual(r["source_inventory"]["release_count"],5)
        self.assertEqual(r["source_inventory"]["unique_text_count"],3)
        self.assertFalse(r["analyzers_rerun"])
        self.assertEqual(set(r["report_digests"]),set(self.paths))
        for k,path in self.paths.items():
            self.assertEqual(r["report_digests"][k]["canonical_sha256"],
                             _digest(json.loads(path.read_text())))

    def test_privacy_metadata_and_replay(self):
        before={p:p.read_bytes() for p in [self.manifest,*self.paths.values()]}
        doc=self.build()
        self.assertEqual(doc,self.build())
        self.assertNotIn("private-title",doc)
        detailed=self.build(include_metadata=True)
        self.assertIn("&lt;script&gt;private-title&lt;/script&gt;",detailed)
        for output in (doc,detailed):
            for secret in ("<script>","salainen","private-source",str(self.root)):
                self.assertNotIn(secret,output)
        self.assertEqual(before,{p:p.read_bytes() for p in before})

    def test_empty(self):
        self.generate([None])
        doc=self.build()
        self.assertIn("Ei tekstejä.",doc)
        self.assertNotIn("<article",doc)

    def test_source_mismatch(self):
        self.mutate("relations",lambda r:r.update(source_manifest_sha256="wrong"))
        with self.assertRaisesRegex(ValueError,"source mismatch"):
            self.build()

    def test_digest_mismatch(self):
        self.mutate("rhythm",lambda r:r.update(extra="changed"))
        with self.assertRaisesRegex(ValueError,"evidence digest"):
            self.build()

    def test_relation_mismatch(self):
        def corrupt(r):
            q=r["records"][0]["scopes"]["within_line"]["written_rhyme"]
            q["one_nucleus"]+=10
        self.mutate("relations",corrupt)
        with self.assertRaisesRegex(ValueError,"rhyme mismatch"):
            self.build()

    def test_disclosed_report_rejected(self):
        self.mutate("relations",lambda r:r["method"].update(include_terms=True))
        with self.assertRaisesRegex(ValueError,"private summary"):
            self.build()

    def test_budgets(self):
        for key in ("MAX_REPORT_BYTES","MAX_TOTAL_BYTES","MAX_OUTPUT_BYTES"):
            with patch.object(studio,key,1),self.assertRaises(ValueError):
                self.build()
        with self.assertRaises(ValueError):
            studio.build_studio(self.manifest,{})
        with self.assertRaises(ValueError):
            self.build(include_metadata=1)

    def test_cli(self):
        args=[str(self.manifest)]
        for k,p in self.paths.items():
            args.extend(["--"+k,str(p)])
        out=StringIO()
        with patch("sys.stdout",out):
            self.assertEqual(studio.main(args),0)
        self.assertEqual(out.getvalue(),self.build())
        out=StringIO()
        with patch("sys.stdout",out),patch.object(studio,"MAX_OUTPUT_BYTES",1):
            with self.assertRaises(SystemExit) as exc:
                studio.main(args)
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
