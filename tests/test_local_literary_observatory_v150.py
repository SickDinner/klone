import hashlib
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from klone import local_literary_observatory as obs
from klone.local_lyric_corpus_lexicon import corpus_lexicon
from klone.local_lyric_motifs import motif_study


def payloads(doc):
    return [json.loads(unescape(p)) for p in re.findall(r"<pre>(.*?)</pre>", doc, re.S)]


class Inspect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "href" in attrs:
            self.links.append(attrs["href"])


class LiteraryObservatoryV150(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "manifest.json"
        self.make_manifest()

    def make_manifest(self, texts=("privateword meri privateword meri", "privateword meri", None)):
        rows = [{"source":"private-source", "release_id":str(i),
                 "title":"private-title <script>", "status":"missing" if t is None else "complete",
                 "lyrics":t} for i,t in enumerate(texts)]
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1", "releases":rows}),
                             encoding="utf-8")

    def test_complete_evidence(self):
        for include in (False,True):
            with self.subTest(include=include):
                doc = obs.build_observatory(self.path,limit=5,include_terms=include)
                actual = payloads(doc)
                expected = [corpus_lexicon(self.path,limit=5,include_words=include)]
                expected.extend(motif_study(self.path,size=n,limit=5,include_phrases=include)
                                for n in (2,3,4,5))
                self.assertEqual(actual,expected)
                for r in actual:
                    digest = hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=True,
                        separators=(",",":"),allow_nan=False).encode()).hexdigest()
                    self.assertIn(digest,doc)

    def test_capture_once(self):
        expected = payloads(obs.build_observatory(self.path))
        prepare = obs._prepare
        def capture(path):
            result = prepare(path)
            self.make_manifest(("changed text",))
            return result
        with patch.object(obs,"_prepare",side_effect=capture) as call:
            doc = obs.build_observatory(self.path)
        call.assert_called_once_with(self.path)
        self.assertEqual(payloads(doc),expected)
        self.assertNotEqual(payloads(obs.build_observatory(self.path)),expected)

    def test_privacy_and_replay(self):
        raw = self.path.read_bytes()
        doc = obs.build_observatory(self.path)
        self.assertEqual(doc,obs.build_observatory(self.path))
        for value in ("privateword","private-source","private-title",str(self.root)):
            self.assertNotIn(value,doc)
        self.assertIn("privateword",obs.build_observatory(self.path,include_terms=True))
        self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(list(self.root.iterdir()),[self.path])

    def test_static_navigation(self):
        doc = obs.build_observatory(self.path)
        p = Inspect()
        p.feed(doc)
        self.assertEqual(len(p.ids),len(set(p.ids)))
        self.assertEqual(len(p.links),5)
        self.assertTrue(all(link.startswith("#") and link[1:] in p.ids for link in p.links))
        self.assertFalse(set(p.tags) & {"script","iframe","form","img","link","object"})
        self.assertIn("Content-Security-Policy",doc)
        self.assertIn("Not defined",doc)

    def test_missing_only(self):
        self.make_manifest((None,None))
        doc = obs.build_observatory(self.path)
        reports = payloads(doc)
        self.assertEqual(len(reports),5)
        self.assertEqual(reports[0]["source_inventory"]["status_counts"]["missing"],2)
        self.assertIsNone(reports[0]["summary"]["entropy_bits"])
        self.assertTrue(all(not r["records"] for r in reports))

    def test_duplicates(self):
        self.make_manifest(("kivi meri","kivi meri","kivi meri tuuli",None))
        reports = payloads(obs.build_observatory(self.path))
        for r in reports:
            self.assertEqual(r["source_inventory"]["release_count"],4)
            self.assertEqual(r["source_inventory"]["unique_text_count"],2)
            self.assertEqual(r["source_inventory"]["duplicate_text_references"],1)
        self.assertEqual(reports[0]["summary"]["word_count"],5)
        self.assertEqual(reports[1]["summary"]["cross_text_motif_count"],1)

    def test_invalid_and_budget(self):
        for kw in ({"limit":0},{"limit":101},{"limit":True},{"include_terms":1}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                obs.build_observatory(self.path,**kw)
        with patch.object(obs,"MAX_HTML_BYTES",1),self.assertRaises(ValueError):
            obs.build_observatory(self.path)

    def test_source_mismatch(self):
        original = obs._lexicon
        def mismatched(*args,**kwargs):
            r = original(*args,**kwargs)
            r["source_manifest_sha256"] = "0"*64
            return r
        with patch.object(obs,"_lexicon",side_effect=mismatched),self.assertRaises(ValueError):
            obs.build_observatory(self.path)

    def test_cli(self):
        args = [sys.executable,"-m","klone.local_literary_observatory",str(self.path)]
        raw = subprocess.check_output(args)
        self.assertEqual(raw,subprocess.check_output(args))
        self.assertNotIn(b"privateword",raw)
        self.assertIn(b"privateword",subprocess.check_output(args+["--include-terms"]))
        result = subprocess.run(args+["--limit","0"],capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout,b"")
