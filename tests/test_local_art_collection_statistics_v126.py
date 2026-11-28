"""Tests for bounded, descriptive artwork collection statistics."""
from contextlib import redirect_stdout, redirect_stderr
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from PIL import Image
from klone.local_creative_archive import creative_archive
from klone.local_art_collection_statistics import collection_statistics, main


class LocalArtCollectionStatisticsV126(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def lyric(self,name,text):
        path = self.root/(name+".txt")
        path.write_text(text,encoding="utf-8")
        return ("lyrics",path)

    def image(self,name,value):
        path = self.root/(name+".png")
        Image.new("RGB",(4,4),(value,)*3).save(path)
        return ("image",path)

    def audio(self,name,rate=8000,amp=0,channels=1):
        path = self.root/(name+".wav")
        import struct
        with wave.open(str(path),"wb") as f:
            f.setnchannels(channels)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(struct.pack("<h",amp)*1024*channels)
        return ("audio",path)

    def test_deduplicate_across_batches(self):
        a = self.lyric("a","Yö")
        b = self.lyric("b","Yö")
        r = collection_statistics([a]*12+[b])
        self.assertEqual(r["inventory"],{
            "selection_count":13,"unique_record_count":1,
            "duplicate_selection_count":12,"records_by_media_kind":{"lyrics":1}})
        self.assertEqual(r["groups"][0]["metrics"]["word_count"]["defined_count"],1)

    def test_distinct_bytes_equal_metrics(self):
        a = self.lyric("a","Yö")
        b = self.lyric("b","YÖ!")
        r = collection_statistics([a,b])
        self.assertEqual(r["inventory"]["unique_record_count"],2)
        self.assertEqual(r["groups"][0]["metrics"]["word_count"]["population_sd"],0)

    def test_quartiles_population_sd(self):
        items = [self.lyric(str(n),"sana "*n) for n in (1,2,3,4)]
        m = collection_statistics(items)["groups"][0]["metrics"]["word_count"]
        self.assertEqual([m[k] for k in ("minimum","q1","median","q3","maximum","mean")],
                         [1,1.75,2.5,3.25,4,2.5])
        self.assertAlmostEqual(m["population_sd"],1.25**.5)
        self.assertEqual(m["outlier_screen"]["status"],"insufficient_defined_observations")

    def test_missing_not_zero(self):
        items = [self.lyric("empty",""),self.lyric("one","Yö"),self.lyric("two","Yö saapuu")]
        g = collection_statistics(items)["groups"][0]
        m = g["metrics"]["type_token_ratio"]
        self.assertEqual((m["defined_count"],m["missing_count"],m["mean"]),(2,1,1))
        self.assertEqual(g["metrics"]["word_count"]["defined_count"],3)
        m = g["metrics"]["distinct_end_word_suffix_match_fraction"]
        self.assertEqual((m["defined_count"],m["missing_count"],m["mean"]),(0,3,None))
        p = next(c for c in g["correlations"] if c["metrics"]==["word_count","type_token_ratio"])
        self.assertEqual((p["paired_count"],p["excluded_count"],p["pearson_r"]),(2,1,None))

    def test_correlation_and_constant(self):
        items = [self.lyric(str(n)," ".join(["yö","sana","valo"][:n])) for n in (1,2,3)]
        g = collection_statistics(items)["groups"][0]
        p,q = g["correlations"][:2]
        self.assertAlmostEqual(p["pearson_r"],1)
        self.assertEqual(p["status"],"descriptive_only")
        self.assertEqual(q["status"],"constant_variable")
        self.assertIsNone(q["pearson_r"])

    def test_tukey_screen(self):
        items = [self.lyric(str(n),"sana "*n) for n in (1,2,3,4,5,6,7,30)]
        g = collection_statistics(items)["groups"][0]
        m = g["metrics"]["word_count"]["outlier_screen"]
        self.assertEqual(m["status"],"descriptive_tukey_fences")
        expected = next(r["record_id"] for r in g["observations"] if r["values"]["word_count"]==30)
        self.assertEqual(m["record_ids"],[expected])

    def test_zero_iqr(self):
        items = [self.lyric(str(n),"sana"+"!"*n) for n in range(8)]
        m = collection_statistics(items)["groups"][0]["metrics"]["word_count"]["outlier_screen"]
        self.assertEqual(m["status"],"zero_iqr")
        self.assertEqual(m["record_ids"],[])

    def test_media_and_audio_context_groups(self):
        items = [self.image("gray",128),self.lyric("a","Yö"),
                 self.audio("silent"),self.audio("dc",amp=8192),
                 self.audio("rate",rate=16000),self.audio("stereo",channels=2)]
        r = collection_statistics(items)
        self.assertEqual(r["inventory"]["records_by_media_kind"],{"audio":4,"image":1,"lyrics":1})
        audio = [g for g in r["groups"] if g["media_kind"]=="audio"]
        self.assertEqual([g["record_count"] for g in audio],[2,1,1])
        m = audio[0]["metrics"]["sampled_power_centroid_hz"]
        self.assertEqual((m["defined_count"],m["missing_count"],m["mean"]),(1,1,0))
        self.assertEqual(audio[0]["metrics"]["combined_channel_rms"]["mean"],.125)

    def test_replay_order_and_privacy(self):
        items = [self.lyric("private_name","Uniikkisana"),self.image("private_art",128)]
        r = collection_statistics(items)
        self.assertEqual(r,collection_statistics(items))
        self.assertEqual(r,collection_statistics(list(reversed(items))))
        payload = json.dumps(r).lower()
        self.assertNotIn("uniikkisana",payload)
        self.assertNotIn("private_name",payload)
        self.assertNotIn(str(self.root),payload)

    def test_inconsistent_cross_batch_report(self):
        a = self.lyric("a","Yö")
        archive = creative_archive([a])
        changed = copy.deepcopy(archive)
        changed["records"][0]["report_sha256"] = "different"
        with patch("klone.local_art_collection_statistics.MAX_ITEMS",1),patch(
            "klone.local_art_collection_statistics.creative_archive",side_effect=[archive,changed]
        ),self.assertRaisesRegex(ValueError,"inconsistent report"):
            collection_statistics([a,a])

    def test_selection_limits(self):
        a = self.lyric("a","Yö")
        for items in ([],[a]*49,[("unknown",a[1])]):
            with self.subTest(count=len(items)),self.assertRaises(ValueError):
                collection_statistics(items)

    def test_cli_abort_no_partial(self):
        a = self.lyric("a","Yö")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["--item",a[0],str(a[1])]),0)
        self.assertEqual(json.loads(out.getvalue()),collection_statistics([a]))
        failed = io.StringIO()
        with redirect_stdout(failed),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main(["--item",a[0],str(a[1]),"--item","lyrics",str(self.root/"missing.txt")])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(failed.getvalue(),"")
