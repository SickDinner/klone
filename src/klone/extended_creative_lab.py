"""Extended offline artwork laboratory; explicit local selections only.

Base records are captured once and reused for comparisons and statistics.
Advanced analyzers must report the same source-byte fingerprint.
"""
from __future__ import annotations

import argparse
import wave
from pathlib import Path

from PIL import Image
from .local_creative_archive import creative_archive, _digest
from .local_creative_lab_report import CSS, _e, _table, _details, _limits, _record_summary
from .local_art_collection_statistics import _summarize_records
from .local_art_comparison import _compare_records
from .finnish_syllable_study import analyze_syllables
from .finnish_poetry_patterns import analyze_poetry
from .local_music_pulse_study import _pulses_from_audio_report
from .icc_art_color_study import analyze_icc_colors
from .art_metric_validation import validation_study
from .art_reference_validation import reference_validation

MAX_COMPARISONS = 3


def build_study(items, comparisons=()):
    items = [(kind, Path(path)) for kind,path in items]
    pairs = [(kind, Path(a), Path(b)) for kind,a,b in comparisons]
    if len(pairs) > MAX_COMPARISONS:
        raise ValueError("at most three comparisons")
    selected = set(items)
    if any((kind,a) not in selected or (kind,b) not in selected for kind,a,b in pairs):
        raise ValueError("comparison endpoints must be selected with --item")
    archive = creative_archive(items)
    records = {r["record_id"]:r for r in archive["records"]}
    by_selection = {}
    paths = {}
    for key,selection in zip(items,archive["selections"],strict=True):
        rid = selection["record_id"]
        if key in by_selection and by_selection[key] != rid:
            raise ValueError("repeated artwork selection changed during analysis")
        by_selection[key] = rid
        paths.setdefault(rid,key[1])
    analyzers = {"image":(analyze_icc_colors,), "audio":(),
                 "lyrics":(analyze_syllables,analyze_poetry)}
    advanced = []
    for rid,record in records.items():
        kind = record["media_kind"]
        reports = ([_pulses_from_audio_report(record["report"])] if kind == "audio"
                   else (analyzer(paths[rid]) for analyzer in analyzers[kind]))
        for report in reports:
            if report["source"]["sha256"] != record["source_sha256"]:
                raise ValueError("source changed between base and advanced analysis")
            advanced.append({"record_id":rid,"report_schema":report["schema"],
                             "report_sha256":_digest(report),"report":report})
    return {
        "schema":"klone.extended_creative_lab.v1",
        "archive":archive,
        "advanced_reports":advanced,
        "comparisons":[_compare_records(records[by_selection[(kind,a)]],
                                        records[by_selection[(kind,b)]])
                       for kind,a,b in pairs],
        "statistics":_summarize_records(records,len(items)),
        "synthetic_validation":validation_study(),
        "reference_validation":reference_validation(),
        "limitations":[
            "At most twelve explicitly selected local artworks, three explicitly selected comparisons.",
            "Advanced image and lyric analyzers reread one path per unique source; source hash mismatch aborts the whole report. Audio pulse descriptors reuse the captured base audio report.",
            "Matching content fingerprints do not constitute an atomic filesystem snapshot or authenticated provenance.",
            "Advanced image analysis requires RGB/RGBA; advanced lyrics assume written Finnish; all existing analyzer limits apply.",
            "Collection statistics reuse base measurements, not advanced ICC, pulse or poetry measurements.",
            "Validation concerns controlled numerical fixtures, not the artistic quality of selected works or human observers.",
            "No raw artwork, lyric text, paths, remote assets, JavaScript, network or persistent memory.",
        ],
    }


def _advanced_summary(report):
    schema = report["schema"]
    if schema == "klone.icc_art_color_study.v1":
        rows = [("Color management",report["color_management"]["status"]),
                ("Assumed sRGB mean Lab D65",report["assumed_srgb_metrics"]["mean_lab_d65"]),
                ("ICC-converted mean Lab D65",None if report["icc_converted_srgb_metrics"] is None
                 else report["icc_converted_srgb_metrics"]["mean_lab_d65"]),
                ("Mean interpretation Delta E76",None if report["profile_interpretation_difference"] is None
                 else report["profile_interpretation_difference"]["mean_delta_e76_d65"])]
    elif schema == "klone.local_music_pulse_study.v1":
        rows = [("Detected pulses",report["pulse_pattern"]["pulse_count"]),
                ("Pulse rate candidate BPM",report["pulse_rate_candidate"]["bpm"]),
                ("Candidate status",report["pulse_rate_candidate"]["status"]),
                ("Interval CV",report["pulse_pattern"]["interval_population_cv"])]
    elif schema == "klone.finnish_syllable_study.v1":
        rows = list(report["summary"].items())
    elif schema == "klone.finnish_poetry_patterns.v1":
        rows = [("Lyric lines",report["structure"]["lyric_lines"]),
                ("Within-line candidate pairs",report["within_line_pairs"]["distinct_word_candidates"]),
                ("Line-end candidate pairs",report["line_end_pairs"]["distinct_word_candidates"]),
                ("Consonant onset match fraction",report["adjacent_consonant_onsets"]["fraction"])]
    else:
        raise ValueError("unexpected advanced report schema")
    return _table(("Descriptor","Value"),rows,"Advanced descriptive measurements")


def render_study(study):
    archive = study["archive"]
    inv = archive["inventory"]
    out = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<title>KLONE V13.1 | Extended creative laboratory</title><style>',CSS,
        '</style></head><body><main><header><p class="muted">KLONE / V13.1</p>',
        '<h1>Extended creative laboratory</h1><p>Local descriptive research; no artistic quality score.</p></header>',
        '<nav aria-label="Report sections">',
    ]
    for key,label in (("inventory","Inventory"),("artworks","Artworks"),("comparisons","Comparisons"),
                      ("statistics","Statistics"),("validation","Validation"),("scope","Scope")):
        out.append('<a href="#'+key+'">'+label+'</a>')
    out.extend(['</nav><section id="inventory"><h2>Collection inventory</h2>',
                _table(("Metric","Value"),[(k,inv[k]) for k in
                       ("selection_count","unique_record_count","duplicate_selection_count")]+
                       [("Advanced reports",len(study["advanced_reports"]))],"Selection accounting"),
                _table(("Medium","Records"),inv["records_by_media_kind"].items(),"Collection by medium"),
                '</section><section id="artworks"><h2>Artwork profiles</h2>'])
    for i,record in enumerate(archive["records"],1):
        rid = record["record_id"]
        out.extend(['<article><h3>Artwork ',_e(i),' / ',_e(record["media_kind"]),'</h3>',
                    '<p>Source SHA-256: <code>',_e(record["source_sha256"]),'</code></p>',
                    _record_summary(record),_limits(record["report"]["limitations"]),
                    _details("Base artwork record",record)])
        for advanced in study["advanced_reports"]:
            if advanced["record_id"] == rid:
                report = advanced["report"]
                out.extend(['<h4>',_e(advanced["report_schema"]),'</h4>',
                            _advanced_summary(report),_limits(report["limitations"]),
                            _details("Complete advanced report",advanced)])
        out.append('</article>')
    out.append('</section><section id="comparisons"><h2>Explicit comparisons</h2>')
    if not study["comparisons"]:
        out.append('<p>No comparisons selected.</p>')
    for r in study["comparisons"]:
        out.extend(['<article>',_table(("Metric","First","Second","Delta","Unit","Status","Note"),
                    [(m["metric"],m["first"],m["second"],m["delta_second_minus_first"],
                      m["unit"],m["status"],m["note"]) for m in r["metrics"]],"Base descriptor differences"),
                    _details("Complete comparison",r),'</article>'])
    out.append('</section><section id="statistics"><h2>Base descriptor collection statistics</h2>')
    for group in study["statistics"]["groups"]:
        out.extend(['<article><h3>',_e(group["media_kind"]),'</h3><p>Context: ',
                    _e(group["context"]),'</p>',
                    _table(("Metric","Defined","Missing","Mean","Median","SD"),
                           [(k,m["defined_count"],m["missing_count"],m["mean"],m["median"],
                             m["population_sd"]) for k,m in group["metrics"].items()],"Descriptive distributions"),
                    _table(("Metrics","Pairs","Excluded","Pearson r","Status"),
                           [(c["metrics"],c["paired_count"],c["excluded_count"],c["pearson_r"],c["status"])
                            for c in group["correlations"]],"Descriptive correlations"),'</article>'])
    out.extend([_limits(study["statistics"]["limitations"]),_details("Complete statistics",study["statistics"]),
                '</section><section id="validation"><h2>Numerical validation</h2>'])
    for label,key in (("Synthetic fixture validation","synthetic_validation"),
                      ("External numerical reference and analytic checks","reference_validation")):
        v = study[key]
        out.extend(['<article><h3>',_e(label),'</h3>',
                    _table(("Status","Count"),sorted(v["status_counts"].items()),"Validation totals"),
                    _table(("Check","Status"),[(c["id"],c["status"]) for c in v["checks"]],"Validation outcomes"),
                    _limits(v["limitations"]),_details("Complete validation payload",v),'</article>'])
    out.extend(['</section><section id="scope"><h2>Scope and limitations</h2>',
                _limits(study["limitations"]),_limits(archive["limitations"]),
                _details("Complete collection",archive),
                '</section><footer class="muted">KLONE V13.1 / Offline static report</footer></main></body></html>'])
    return "".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item",nargs=2,action="append",required=True,metavar=("KIND","PATH"))
    parser.add_argument("--compare",nargs=3,action="append",default=[],metavar=("KIND","FIRST","SECOND"))
    args = parser.parse_args(argv)
    try:
        study = build_study(args.item,args.compare)
        document = render_study(study)
    except (OSError,ValueError,EOFError,wave.Error,Image.DecompressionBombError) as exc:
        parser.exit(2,"Extended creative laboratory failed: "+str(exc)+"\n")
    print(document)
    return 1 if any(study[k]["status_counts"].get("failed",0)
                    for k in ("synthetic_validation","reference_validation")) else 0


if __name__ == "__main__":
    raise SystemExit(main())
