"""Regression checks for the V13.1 local artwork refactoring."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import wave

from klone.local_lyric_input import read_lyric_input
from klone.local_art_lyrics_study import analyze_lyrics
from klone.finnish_syllable_study import analyze_syllables
from klone.finnish_poetry_patterns import analyze_poetry
from klone.local_art_audio_study import analyze_audio
from klone.local_music_pulse_study import analyze_music_pulses, _pulses_from_audio_report
from klone.extended_creative_lab import build_study, render_study
from klone.local_creative_archive import creative_archive


class CreativeLabReuseV131(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lyrics = self.root / "lyrics.txt"
        self.audio = self.root / "music.wav"
        self.lyrics.write_bytes(b"\xef\xbb\xbf[Verse]\r\nSana soi\r\n")
        with wave.open(str(self.audio), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(8000)
            f.writeframes(b"\0\0" * 800)

    def test_reader_bom_and_line_endings(self):
        data, lines = read_lyric_input(self.lyrics, max_bytes=100,
            max_lines=2, max_line_chars=20, regular_file_message="regular only")
        self.assertEqual(data, self.lyrics.read_bytes())
        self.assertEqual(lines, ["[Verse]", "Sana soi"])

    def test_reader_directory(self):
        with self.assertRaisesRegex(ValueError, "regular only"):
            read_lyric_input(self.root, max_bytes=100, max_lines=2,
                max_line_chars=20, regular_file_message="regular only")

    def test_lyric_source_consistency(self):
        reports = [fn(self.lyrics) for fn in
                   (analyze_lyrics, analyze_syllables, analyze_poetry)]
        self.assertEqual(len({r["source"]["sha256"] for r in reports}), 1)
        self.assertEqual(reports[0]["structure"]["lyric_line_count"], 1)
        self.assertEqual(reports[1]["summary"]["word_token_count"], 2)
        self.assertEqual(reports[2]["structure"]["word_tokens"], 2)

    def test_pulse_report_matches_standalone(self):
        base = analyze_audio(self.audio)
        self.assertEqual(_pulses_from_audio_report(base), analyze_music_pulses(self.audio))

    def test_audio_not_reopened_for_advanced_analysis(self):
        def capture_then_remove(items):
            archive = creative_archive(items)
            self.audio.unlink()
            return archive
        expected = analyze_music_pulses(self.audio)
        with patch("klone.extended_creative_lab.creative_archive", side_effect=capture_then_remove):
            study = build_study([("audio", self.audio)])
        self.assertFalse(self.audio.exists())
        self.assertEqual(study["advanced_reports"][0]["report"], expected)

    def test_audio_base_analysis_once(self):
        with patch("klone.local_creative_archive.analyze_audio", wraps=analyze_audio) as base:
            with patch("klone.local_music_pulse_study.analyze_audio",
                       side_effect=AssertionError("unexpected audio reread")):
                study = build_study([("audio", self.audio)])
            self.assertEqual(base.call_count, 1)
        self.assertEqual(len(study["advanced_reports"]), 1)

    def test_render_version_and_replay(self):
        items = [("lyrics", self.lyrics), ("audio", self.audio)]
        first = build_study(items)
        second = build_study(items)
        self.assertEqual(first, second)
        html = render_study(first)
        self.assertIn("V13.1", html)
        self.assertEqual(html, render_study(second))
