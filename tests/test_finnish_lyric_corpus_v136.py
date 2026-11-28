from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from klone.finnish_lyric_corpus import corpus_study, EXTENT, RELATIVE, main
from klone.local_art_version_study import _lyric_details


class FinnishLyricCorpusV136(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self,name,text):
        p = self.root / name
        p.write_text(text,encoding="utf-8")
        return p

    def examples(self):
        return [
            self.write("a.txt","Kantaa rantaa\n"),
            self.write("b.txt","Kantaa rantaa\nKivi\n"),
            self.write("c.txt","Maa saa\nYö jää\nKaikuva vaikuva\n"),
        ]

    def test_separate_feature_views(self):
        r = corpus_study(self.examples())
        self.assertEqual([v["view"] for v in r["views"]],["extent","relative"])
        for view, names in zip(r["views"],(EXTENT,RELATIVE)):
            p = view["profile"]
            self.assertEqual([f["metric"] for f in p["features"]],list(names))
            self.assertEqual(p["pair_count"],3)
            self.assertEqual(set(view["descriptive_statistics"]),set(names))
        self.assertFalse(set(EXTENT)&set(RELATIVE))

    def test_token_denominator(self):
        r = corpus_study([self.write("private.txt","vaa'an soi")])
        v = r["observations"][0]["values"]
        self.assertEqual(v["word_count"],3)
        self.assertEqual(v["syllable_token_count"],2)
        self.assertEqual(v["estimated_syllable_token_fraction"],.5)
        self.assertIsNone(v["whole_text_primary_syllables"])
        self.assertIsNone(v["primary_syllables_per_syllable_token"])

    def test_empty(self):
        r = corpus_study([self.write("empty.txt","[Intro]\n")])
        v = r["observations"][0]["values"]
        for key in ("estimated_syllable_token_fraction","flagged_syllable_token_fraction",
                    "primary_syllables_per_syllable_token","rhyme_connected_occurrence_fraction"):
            self.assertIsNone(v[key])
        self.assertEqual(v["syllable_token_count"],0)
        self.assertEqual(r["views"][0]["profile"]["status"],"insufficient_records")

    def test_advanced_metrics(self):
        r = corpus_study([self.write("a.txt","Kantaa rantaa kantaa")])
        v = r["observations"][0]["values"]
        self.assertEqual(v["whole_text_primary_syllables"],6)
        self.assertEqual(v["primary_syllables_per_syllable_token"],2)
        self.assertEqual(v["rhyme_candidate_edges"],2)
        self.assertEqual(v["rhyme_connected_occurrence_fraction"],1)
        self.assertEqual(v["rhyme_component_count"],1)
        self.assertEqual(len(r["observations"][0]["advanced_sources"]),2)

    def test_cross_batch_deduplication(self):
        paths = self.examples()
        with patch("klone.finnish_lyric_corpus._lyric_details",wraps=_lyric_details) as detail:
            r = corpus_study(paths*5)
        self.assertEqual(detail.call_count,3)
        self.assertEqual(r["inventory"],{"selection_count":15,"unique_record_count":3,
                                         "duplicate_selection_count":12})

    def test_fingerprint_change_aborts(self):
        p = self.write("a.txt","Kantaa rantaa")
        def changed(path,record):
            path.write_text("Kivi",encoding="utf-8")
            return _lyric_details(path,record)
        with patch("klone.finnish_lyric_corpus._lyric_details",side_effect=changed):
            with self.assertRaisesRegex(ValueError,"changed"):
                corpus_study([p])

    def test_missing_feature_excluded(self):
        paths = self.examples()+[self.write("d.txt","vaa'an soi")]
        r = corpus_study(paths)
        for view, key in zip(r["views"],("whole_text_primary_syllables",
                                        "primary_syllables_per_syllable_token")):
            f = next(f for f in view["profile"]["features"] if f["metric"]==key)
            self.assertEqual(f["status"],"missing_values")
            self.assertEqual(f["missing_count"],1)
            self.assertNotIn(key,view["profile"]["included_metrics"])

    def test_order_replay_and_privacy(self):
        paths = self.examples()
        a = corpus_study(paths)
        self.assertEqual(a,corpus_study(paths[::-1]))
        raw = json.dumps(a,allow_nan=False)
        self.assertNotIn(str(self.root),raw)
        self.assertNotIn("Kantaa",raw)

    def test_limits(self):
        p = self.write("a.txt","Maa")
        for paths in ([],[p]*49):
            with self.subTest(count=len(paths)), self.assertRaises(ValueError):
                corpus_study(paths)

    def test_cli(self):
        paths = self.examples()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(p) for p in paths]),0)
        self.assertEqual(json.loads(out.getvalue()),corpus_study(paths))
        out = io.StringIO()
        with redirect_stdout(out),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main([str(self.root/"missing.txt")])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
