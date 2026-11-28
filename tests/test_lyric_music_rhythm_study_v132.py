"""Controlled examples for the V13.2 composition scenario."""
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import wave

from klone.lyric_music_rhythm_study import rhythm_study, main


class LyricMusicRhythmStudyV132(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lyrics = self.root/"private_lyrics.txt"
        self.audio = self.root/"private_music.wav"
        self.lyrics.write_text("[Verse]\nRadio soi\nRakkautta\nvaa'an soi\n",encoding="utf-8")
        self.write_music([1,6,11,16],18)

    def write_music(self, indices, count):
        data = bytearray()
        for i in range(count):
            amp = 8192 if i in indices else 0
            data.extend(struct.pack("<hhhh",0,amp,0,-amp)*200)
        with wave.open(str(self.audio),"wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(8000)
            f.writeframes(data)

    def study(self, pulses=4):
        return rhythm_study(self.lyrics,self.audio,pulses_per_line=pulses)

    def test_regular_120(self):
        r = self.study()
        self.assertEqual(r["scenario"]["pulse_rate_candidate_bpm"],120)
        self.assertEqual(r["scenario"]["hypothetical_seconds_per_line"],2)
        self.assertFalse(r["scenario"]["observed_alignment"])
        line = r["line_metrics"][0]
        self.assertEqual(line["source_line"],2)
        self.assertEqual(line["primary_syllable_count"],4)
        self.assertEqual(line["primary_syllables_per_pulse"],1)
        self.assertEqual(line["primary_syllables_per_second"],2)

    def test_regular_60_and_budget(self):
        self.write_music([1,11,21,31],33)
        r = self.study(8)
        self.assertEqual(r["scenario"]["pulse_rate_candidate_bpm"],60)
        self.assertEqual(r["scenario"]["hypothetical_seconds_per_line"],8)
        self.assertEqual(r["line_metrics"][0]["primary_syllables_per_pulse"],.5)
        self.assertEqual(r["line_metrics"][0]["primary_syllables_per_second"],.5)

    def test_alternate_syllables(self):
        line = self.study()["line_metrics"][1]
        self.assertEqual(line["primary_syllable_count"],3)
        self.assertEqual(line["alternate_syllable_count"],4)
        self.assertEqual(line["primary_syllables_per_second"],1.5)
        self.assertEqual(line["alternate_syllables_per_second"],2)

    def test_incomplete_not_zero(self):
        r = self.study()
        line = r["line_metrics"][2]
        self.assertEqual(line["status"],"incomplete_syllable_estimate")
        for key in ("primary_syllable_count","alternate_syllable_count",
                    "primary_syllables_per_pulse","alternate_syllables_per_pulse",
                    "primary_syllables_per_second","alternate_syllables_per_second"):
            self.assertIsNone(line[key])
        self.assertEqual(r["summary"],{"lyric_line_count":3,
            "complete_syllable_estimate_lines":2,"incomplete_syllable_estimate_lines":1,
            "time_density_available_lines":2})

    def test_missing_pulse_rate(self):
        for indices,count,status in (([],20,"no_complete_block_energy"),
                ([1,6,12,17],19,"unequal_block_intervals")):
            with self.subTest(status=status):
                self.write_music(indices,count)
                r = self.study()
                self.assertEqual(r["scenario"]["pulse_rate_status"],status)
                self.assertIsNone(r["scenario"]["hypothetical_seconds_per_line"])
                self.assertEqual(r["summary"]["time_density_available_lines"],0)
                self.assertEqual(r["line_metrics"][0]["primary_syllables_per_pulse"],1)
                self.assertIsNone(r["line_metrics"][0]["primary_syllables_per_second"])

    def test_empty_lyrics(self):
        self.lyrics.write_text("[Chorus]\n",encoding="utf-8")
        r = self.study()
        self.assertEqual(r["line_metrics"],[])
        self.assertEqual(r["summary"]["lyric_line_count"],0)

    def test_budget_validation(self):
        for budget in (0,33,True,4.0,"4"):
            with self.subTest(budget=budget),self.assertRaises(ValueError):
                self.study(budget)

    def test_replay_privacy_and_cli(self):
        before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.lyrics,self.audio)]
        r = self.study()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.lyrics),str(self.audio),"--pulses-per-line","4"]),0)
        self.assertEqual(json.loads(out.getvalue()),r)
        self.assertEqual(r,self.study())
        self.assertNotIn("Radio soi",out.getvalue())
        self.assertNotIn(str(self.root),out.getvalue())
        self.assertEqual([r["sources"][k]["sha256"] for k in ("lyrics","audio")],before)
        self.assertEqual([hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.lyrics,self.audio)],before)

    def test_cli_missing_file_no_partial_output(self):
        out = io.StringIO()
        with redirect_stdout(out),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main([str(self.root/"missing.txt"),str(self.audio),"--pulses-per-line","4"])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
