"""Coarse rhythmic pulse study for explicitly selected local music WAV.

Reuses the V11.3 music RMS envelope. Estimates repetition of separated
musical energy pulses, not perceived beat, meter, or general song tempo.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import statistics
import wave

from .local_art_audio_study import analyze_audio

LOW_FRACTION = 0.10
HIGH_FRACTION = 0.25
MIN_PULSES = 4
MIN_INTERVAL_BLOCKS = 3
MAX_INTERVAL_BLOCKS = 15


def analyze_music_pulses(path):
    return _pulses_from_audio_report(analyze_audio(Path(path)))


def _pulses_from_audio_report(report):
    """Derive pulse descriptors from an already captured V11.3 audio report."""
    source = report["source"]
    rate = source["sample_rate_hz"]
    frames = source["frames"]
    block = rate // 10
    block_seconds = block / rate
    complete_count, remaining = divmod(frames, block)
    envelope = report["envelope"]["rms"][:complete_count]
    peak = max(envelope, default=0.0)
    low = peak * LOW_FRACTION if peak else None
    high = peak * HIGH_FRACTION if peak else None
    pulses = []
    # No assumed preceding silence: a loud first block is not an onset.
    armed = False
    if peak:
        for i, value in enumerate(envelope):
            if value <= low:
                armed = True
            elif armed and value >= high:
                pulses.append(i)
                armed = False

    gaps = [b-a for a,b in zip(pulses,pulses[1:])]
    median = statistics.median(gaps) if gaps else None
    cv = statistics.pstdev(gaps)/statistics.mean(gaps) if gaps else None
    bpm = None
    if not complete_count:
        status = "no_complete_blocks"
    elif not peak:
        status = "no_complete_block_energy"
    elif len(pulses) < MIN_PULSES:
        status = "insufficient_pulses"
    elif len(set(gaps)) != 1:
        status = "unequal_block_intervals"
    elif not MIN_INTERVAL_BLOCKS <= gaps[0] <= MAX_INTERVAL_BLOCKS:
        status = "interval_outside_candidate_range"
    else:
        status = "equal_block_interval_candidate"
        bpm = 60 / (gaps[0] * block_seconds)

    return {
        "schema":"klone.local_music_pulse_study.v1",
        "source":dict(source),
        "envelope_context":{
            "nominal_block_ms":100,"complete_block_frames":block,
            "complete_block_seconds":block_seconds,
            "complete_block_count":complete_count,
            "excluded_partial_block_frames":remaining,
            "maximum_complete_block_rms":peak if complete_count else None,
            "low_threshold_rms":low,"high_threshold_rms":high,
            "low_fraction_of_maximum":LOW_FRACTION,"high_fraction_of_maximum":HIGH_FRACTION,
        },
        "pulse_pattern":{
            "pulse_count":len(pulses),
            "pulse_block_indices":pulses,
            "approximate_block_start_seconds":[i*block/rate for i in pulses],
            "interval_blocks":gaps,
            "interval_seconds":[g*block/rate for g in gaps],
            "median_interval_seconds":None if median is None else median*block/rate,
            "interval_population_cv":cv,
        },
        "pulse_rate_candidate":{
            "status":status,"bpm":bpm,
            "minimum_pulse_count":MIN_PULSES,
            "allowed_equal_interval_blocks":[MIN_INTERVAL_BLOCKS,MAX_INTERVAL_BLOCKS],
        },
        "limitations":[
            "Explicit local music PCM WAV only; inherits V11.3 input limits.",
            "Coarse combined-channel RMS blocks; exact block duration depends on sample rate.",
            "Final partial block excluded, so a short nonzero tail may be omitted.",
            "Hysteresis requires a low block before a high block; first loud block is not an onset.",
            "Thresholds are relative to maximum complete-block RMS, not perceived loudness.",
            "Pulse times identify block starts, not exact musical note onset times.",
            "At least four rises with exactly equal block gaps of 3–15 blocks required for a candidate.",
            "Unequal gaps may be due to quantization, syncopation, or tempo variation; no inference among these.",
            "Pulse rate is not verified musical tempo: subdivisions, meter and beat ambiguity remain.",
            "No recording, source classification, speaker inference, network, persistent memory or production integration.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio",type=Path)
    args = parser.parse_args(argv)
    try:
        result = analyze_music_pulses(args.audio)
    except (OSError, ValueError, EOFError, wave.Error) as exc:
        parser.exit(2,"Music pulse study failed: "+str(exc)+"\n")
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
