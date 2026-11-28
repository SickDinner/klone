"""Analytic fixtures for coarse music envelope pulse candidates."""
from array import array
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave

from klone.local_music_pulse_study import analyze_music_pulses, main


class LocalMusicPulseStudyV124(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "private_music.wav"

    def fixture(self, amplitudes, rate=8000, tail=0, stereo=False):
        block = rate // 10
        samples = array("h")
        for amplitude in amplitudes:
            for i in range(block):
                v = (0,amplitude,0,-amplitude)[i%4]
                samples.append(v)
                if stereo:
                    samples.append(-v)
        for i in range(tail):
            samples.append(16000)
            if stereo:
                samples.append(-16000)
        if sys.byteorder != "little":
            samples.byteswap()
        with wave.open(str(self.path),"wb") as f:
            f.setnchannels(2 if stereo else 1)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(samples.tobytes())
        return analyze_music_pulses(self.path)

    def pulses(self, indices, count, **kwargs):
        return self.fixture([8192 if i in indices else 0 for i in range(count)],**kwargs)

    def test_regular_120(self):
        r = self.pulses([1,6,11,16],18)
        p = r["pulse_pattern"]
        self.assertEqual(p["pulse_block_indices"],[1,6,11,16])
        self.assertEqual(p["interval_blocks"],[5,5,5])
        self.assertEqual(p["interval_seconds"],[.5,.5,.5])
        self.assertEqual(p["interval_population_cv"],0)
        self.assertEqual(r["pulse_rate_candidate"]["bpm"],120)

    def test_regular_60(self):
        r = self.pulses([1,11,21,31],33)
        self.assertEqual(r["pulse_rate_candidate"]["bpm"],60)
        self.assertEqual(r["pulse_pattern"]["median_interval_seconds"],1)

    def test_unequal_intervals(self):
        r = self.pulses([1,6,12,17],19)
        self.assertEqual(r["pulse_pattern"]["interval_blocks"],[5,6,5])
        self.assertGreater(r["pulse_pattern"]["interval_population_cv"],0)
        self.assertEqual(r["pulse_rate_candidate"]["status"],"unequal_block_intervals")
        self.assertIsNone(r["pulse_rate_candidate"]["bpm"])

    def test_insufficient_and_initial_block(self):
        r = self.pulses([0,5,10,15],17)
        self.assertEqual(r["pulse_pattern"]["pulse_block_indices"],[5,10,15])
        self.assertEqual(r["pulse_rate_candidate"]["status"],"insufficient_pulses")
        self.assertIsNone(r["pulse_rate_candidate"]["bpm"])

    def test_out_of_range(self):
        r = self.pulses([1,3,5,7],9)
        self.assertEqual(r["pulse_rate_candidate"]["status"],"interval_outside_candidate_range")
        self.assertIsNone(r["pulse_rate_candidate"]["bpm"])

    def test_silence_and_sustained_music(self):
        silent = self.fixture([0]*10)
        self.assertEqual(silent["pulse_rate_candidate"]["status"],"no_complete_block_energy")
        self.assertIsNone(silent["envelope_context"]["high_threshold_rms"])
        self.assertIsNone(silent["pulse_pattern"]["interval_population_cv"])
        sustained = self.fixture([8192]*10)
        self.assertEqual(sustained["pulse_pattern"]["pulse_count"],0)
        self.assertEqual(sustained["pulse_rate_candidate"]["status"],"insufficient_pulses")

    def test_hysteresis(self):
        r = self.fixture([0,16000,3200,16000,0,16000])
        self.assertEqual(r["pulse_pattern"]["pulse_block_indices"],[1,5])

    def test_partial_block_excluded(self):
        r = self.fixture([0]*10,rate=8192,tail=2)
        c = r["envelope_context"]
        self.assertEqual(c["complete_block_frames"],819)
        self.assertEqual(c["complete_block_seconds"],819/8192)
        self.assertEqual(c["complete_block_count"],10)
        self.assertEqual(c["excluded_partial_block_frames"],2)
        self.assertEqual(r["pulse_rate_candidate"]["status"],"no_complete_block_energy")

    def test_no_complete_blocks(self):
        r = self.fixture([],tail=100)
        self.assertEqual(r["pulse_rate_candidate"]["status"],"no_complete_blocks")
        self.assertIsNone(r["envelope_context"]["maximum_complete_block_rms"])
        self.assertIsNone(r["pulse_rate_candidate"]["bpm"])

    def test_stereo_and_gain(self):
        mono = self.pulses([1,6,11,16],18)
        stereo = self.fixture([16384 if i in (1,6,11,16) else 0 for i in range(18)],stereo=True)
        self.assertEqual(mono["pulse_pattern"],stereo["pulse_pattern"])
        self.assertEqual(mono["pulse_rate_candidate"],stereo["pulse_rate_candidate"])
        self.assertEqual(stereo["source"]["channels"],2)

    def test_fingerprint_and_replay(self):
        r = self.pulses([1,6,11,16],18)
        self.assertEqual(r["source"]["sha256"],hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(r,analyze_music_pulses(self.path))
        self.assertNotIn("private_music",json.dumps(r))

    def test_cli_invalid_input(self):
        r = self.pulses([1,6,11,16],18)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),r)
        self.path.write_bytes(b"invalid WAV")
        failed = io.StringIO()
        with redirect_stdout(failed),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main([str(self.path)])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(failed.getvalue(),"")
