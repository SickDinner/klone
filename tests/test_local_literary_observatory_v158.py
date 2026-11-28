from html import unescape
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from klone import local_literary_observatory_v2 as obs
from klone.local_literary_observatory import _digest
from klone.local_lyric_corpus_lexicon import corpus_lexicon
from klone.local_lyric_motifs import motif_study
from klone.local_lyric_poetic_structure import structure_study
from klone.local_lyric_cooccurrence import cooccurrence_study
from klone.local_lyric_corpus_sensitivity import sensitivity_study
from klone.local_lyric_lemma_study import lemma_study


def reports(doc):
    return [json.loads(unescape(x)) for x in re.findall(r"<pre>(.*?)</pre>",doc,re.S)]


class ObservatoryV158(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.manifest = self.root/"manifest.json"
        self.dictionary = self.root/"dictionary.json"
        self.reference = self.root/"reference.json"
        self.write(("[Verse]\nkissan kissa\n[Chorus]\nkissa meri",
                    "kissan meri", "kissan meri", None))
        self.dictionary.write_text(json.dumps({"schema":"klone.lyric_lemma_dictionary.v1",
            "entries":{"kissan":["kissa"],"kissa":["kissa"]}}),encoding="utf-8")
        self.reference.write_text(json.dumps({"schema":"klone.lyric_lemma_reference.v1",
            "cases":[{"form":"kissan","expected_lemma":"kissa"}]}),encoding="utf-8")

    def write(self,texts):
        self.manifest.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "complete","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")

    def build(self,**kw):
        return obs.build_observatory_v2(self.manifest,**kw)

    def test_evidence_equality(self):
        doc=self.build(include_terms=True)
        expected=[corpus_lexicon(self.manifest,include_words=True)]
        expected += [motif_study(self.manifest,size=n,include_phrases=True) for n in (2,3,4,5)]
        expected += [structure_study(self.manifest)]
        expected += [cooccurrence_study(self.manifest,window=n,include_words=True) for n in (1,2,3,4,5)]
        expected += [sensitivity_study(self.manifest)]
        self.assertEqual(reports(doc),expected)
        self.assertEqual(re.findall(r"Canonical SHA-256: <code>([0-9a-f]{64})</code>",doc),
                         [_digest(r) for r in expected])

    def test_capture_once(self):
        with patch.object(obs,"_prepare",wraps=obs._prepare) as prepare:
            self.build(dictionary=self.dictionary)
        self.assertEqual(prepare.call_count,1)

    def test_optional_dictionary(self):
        result=reports(self.build(dictionary=self.dictionary,include_terms=True))
        self.assertEqual(len(result),13)
        self.assertEqual(result[-1],lemma_study(self.manifest,self.dictionary,include_terms=True))

    def test_optional_native_and_reference(self):
        calls=[]
        class Error(Exception):
            pass
        class Engine:
            @staticmethod
            def getVersion():
                return "test-double"
            def __init__(self,language):
                calls.append(language)
            def analyze(self,w):
                base="kissa" if w=="kissan" else w
                return [{"BASEFORM":base,"CLASS":"nimisana","WORDBASES":"+"+base+"("+base+")"}]
            def terminate(self):
                calls.append("terminated")
        with patch.dict(sys.modules,{"libvoikko":SimpleNamespace(Voikko=Engine,VoikkoException=Error)}):
            result=reports(self.build(dictionary=self.dictionary,native=True,reference=self.reference))
        self.assertEqual(calls,["fi","terminated"])
        self.assertEqual(len(result),16)
        self.assertEqual(result[-1]["summary"]["expected_lemma_hit_count"],1)
        self.assertNotIn("source_manifest_sha256",result[-1])
        self.assertIn("source_reference_sha256",result[-1])

    def test_native_is_explicit(self):
        with patch.dict(sys.modules,{"libvoikko":None}):
            self.assertEqual(len(reports(self.build())),12)
            with self.assertRaisesRegex(ValueError,"unavailable"):
                self.build(native=True)
        with self.assertRaisesRegex(ValueError,"requires"):
            self.build(reference=self.reference)

    def test_privacy_replay_navigation(self):
        before=self.manifest.read_bytes()
        doc=self.build()
        self.assertEqual(doc,self.build())
        self.assertEqual(before,self.manifest.read_bytes())
        for value in ("kissan","private-title","private-source",str(self.manifest)):
            self.assertNotIn(value,doc)
        self.assertIn("kissan",self.build(include_terms=True))
        self.assertIn("default-src 'none'",doc)
        self.assertNotIn("<script",doc)
        links=re.findall(r'href="#([^"]+)"',doc)
        ids=re.findall(r'<section id="([^"]+)"',doc)
        self.assertEqual(links,ids)
        self.assertEqual(len(ids),11)

    def test_source_mismatch(self):
        original=obs._lexicon
        def bad(*a,**kw):
            r=original(*a,**kw)
            r["source_manifest_sha256"]="wrong"
            return r
        with patch.object(obs,"_lexicon",side_effect=bad),self.assertRaisesRegex(ValueError,"corpus evidence"):
            self.build()

    def test_record_mismatch(self):
        original=obs._structure
        def bad(*a,**kw):
            r=original(*a,**kw)
            r["records"][0]["word_count"]+=1
            return r
        with patch.object(obs,"_structure",side_effect=bad),self.assertRaisesRegex(ValueError,"record token"):
            self.build()

    def test_missing_only(self):
        self.write((None,None))
        r=reports(self.build())
        self.assertEqual(len(r),12)
        self.assertEqual(r[0]["summary"]["word_count"],0)
        self.assertEqual(r[-1]["leave_one_out_records"],[])

    def test_budgets_and_invalid(self):
        with patch.object(obs,"MAX_HTML_BYTES",1),self.assertRaisesRegex(ValueError,"byte budget"):
            self.build()
        for kw in ({"limit":True},{"limit":0},{"include_terms":1},{"native":1}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                self.build(**kw)

    def test_cli(self):
        args=[sys.executable,"-m","klone.local_literary_observatory_v2",str(self.manifest)]
        raw=subprocess.check_output(args)
        self.assertEqual(raw,subprocess.check_output(args))
        self.assertEqual(raw.decode(),self.build())
        result=subprocess.run(args+["--limit","0"],capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout,b"")
