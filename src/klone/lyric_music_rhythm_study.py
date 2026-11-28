"""Offline composition study of explicitly selected lyrics and music.

Uniform pulse budgets are hypothetical composition scenarios, not alignment.
"""
from __future__ import annotations

import argparse
import json
import wave
from pathlib import Path

from .finnish_syllable_study import analyze_syllables
from .local_music_pulse_study import analyze_music_pulses


def rhythm_study(lyrics, audio, *, pulses_per_line):
    if type(pulses_per_line) is not int or not 1 <= pulses_per_line <= 32:
        raise ValueError("pulses_per_line must be an integer from 1 to 32")
    text = analyze_syllables(lyrics)
    music = analyze_music_pulses(audio)
    candidate = music["pulse_rate_candidate"]
    bpm = candidate["bpm"]
    seconds = 60 * pulses_per_line / bpm if bpm is not None else None
    rows = []
    for line in text["line_metrics"]:
        primary = line["complete_line_candidate_count"]
        alternate = (line["alternate_syllables_in_estimated_words"]
                     if primary is not None else None)
        rows.append({
            "source_line":line["source_line"],
            "word_token_count":line["word_token_count"],
            "unestimated_word_count":line["unestimated_word_count"],
            "flagged_word_count":line["flagged_word_count"],
            "primary_syllable_count":primary,
            "alternate_syllable_count":alternate,
            "primary_syllables_per_pulse":None if primary is None else primary/pulses_per_line,
            "alternate_syllables_per_pulse":None if alternate is None else alternate/pulses_per_line,
            "primary_syllables_per_second":None if primary is None or seconds is None else primary/seconds,
            "alternate_syllables_per_second":None if alternate is None or seconds is None else alternate/seconds,
            "status":"incomplete_syllable_estimate" if primary is None else
                     ("pulse_rate_unavailable" if seconds is None else "hypothetical_density"),
        })
    complete = sum(r["primary_syllable_count"] is not None for r in rows)
    return {
        "schema":"klone.lyric_music_rhythm_study.v1",
        "sources":{
            "lyrics":dict(text["source"]),
            "audio":dict(music["source"]),
        },
        "scenario":{
            "pulses_per_line":pulses_per_line,
            "pulse_rate_candidate_bpm":bpm,
            "pulse_rate_status":candidate["status"],
            "detected_pulse_count":music["pulse_pattern"]["pulse_count"],
            "hypothetical_seconds_per_line":seconds,
            "observed_alignment":False,
        },
        "summary":{
            "lyric_line_count":len(rows),
            "complete_syllable_estimate_lines":complete,
            "incomplete_syllable_estimate_lines":len(rows)-complete,
            "time_density_available_lines":sum(r["primary_syllables_per_second"] is not None for r in rows),
        },
        "line_metrics":rows,
        "limitations":[
            "Explicit local UTF-8 lyrics and PCM WAV music; inherited input limits.",
            "The user supplies a uniform pulse budget per lyric line; no meter, bar structure or alignment inferred.",
            "Pulse rate candidate measures coarse repeated energy rises, not verified musical tempo.",
            "The hypothetical duration extrapolates the pulse interval and is not a measured segment or a claim that the lines fit inside the recording.",
            "Written Finnish syllable candidates may be wrong; alternate counts are not uncertainty bounds.",
            "Incomplete lines have null whole-line densities; missing BPM leaves time densities null.",
            "No vocal timing, stress, melody, quality ranking, raw lyrics, filenames, network or persistent writes.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lyrics",type=Path)
    parser.add_argument("audio",type=Path)
    parser.add_argument("--pulses-per-line",required=True,type=int)
    args = parser.parse_args(argv)
    try:
        report = rhythm_study(args.lyrics,args.audio,pulses_per_line=args.pulses_per_line)
    except (OSError,ValueError,EOFError,wave.Error) as exc:
        parser.exit(2,"Rhythm study failed: "+str(exc)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
