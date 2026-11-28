"""Offline creative studio for explicitly selected artworks, not production KLONE."""
from __future__ import annotations

import argparse
from pathlib import Path
import wave

from PIL import Image
from .extended_creative_lab import build_study, render_study
from .local_creative_lab_report import _details, _table, _limits, _e
from .local_creative_archive import _digest, MAX_ITEMS
from .local_art_multivariate_study import _profile
from .finnish_lyric_corpus import corpus_study
from .local_art_version_study import version_study
from .lyric_music_rhythm_study import rhythm_study
from .art_lightness_observation import lightness_study, JUDGMENTS


def build_studio(items, *, versions=(), rhythms=(), trials=(),
                 tolerance=None, observation_kind=None):
    items = [(kind,Path(path)) for kind,path in items]
    versions, rhythms, trials = list(versions), list(rhythms), list(trials)
    if not 1 <= len(items) <= MAX_ITEMS:
        raise ValueError("select between 1 and 12 artworks")
    if any(k not in ("image","audio","lyrics") for k,_ in items):
        raise ValueError("unsupported artwork kind")
    if len(versions)>3 or len(rhythms)>3 or len(trials)>8:
        raise ValueError("at most three version sequences, three rhythm scenarios, eight trials")

    def selection(i, kind=None):
        if type(i) is not int or not 1 <= i <= len(items):
            raise ValueError("selection index out of range")
        k,p = items[i-1]
        if kind is not None and k != kind:
            raise ValueError("selection medium mismatch")
        return k,p

    for seq in versions:
        if not 2 <= len(seq) <= MAX_ITEMS:
            raise ValueError("select 2 to 12 version positions")
        kind,_ = selection(seq[0])
        for i in seq:
            selection(i,kind)
    for i,j,budget in rhythms:
        selection(i,"lyrics")
        selection(j,"audio")
        if type(budget) is not int or not 1 <= budget <= 32:
            raise ValueError("invalid pulse budget")
    for i,j,judgment in trials:
        selection(i,"image")
        selection(j,"image")
        if judgment not in JUDGMENTS:
            raise ValueError("invalid judgment")
    if trials:
        if tolerance is None or observation_kind not in ("synthetic","human_reported"):
            raise ValueError("trials require tolerance and declared observation origin")
    elif tolerance is not None or observation_kind is not None:
        raise ValueError("observation options require trials")

    lab = build_study(items)
    archive = lab["archive"]
    records = {r["record_id"]:r for r in archive["records"]}
    ordered = [records[s["record_id"]] for s in archive["selections"]]
    derived = {(r["record_id"],r["report_schema"]):r["report_sha256"]
               for r in lab["advanced_reports"]}

    def verify(rid,digest):
        if rid not in records or records[rid]["report_sha256"] != digest:
            raise ValueError("base source or report changed during studio analysis")

    def verify_derived(rid,schema,digest):
        if rid not in records:
            raise ValueError("unselected derived source")
        key = (rid,schema)
        if key in derived and derived[key] != digest:
            raise ValueError("derived report changed during studio analysis")
        derived[key] = digest

    lyric_paths = [p for k,p in items if k=="lyrics"]
    corpus = corpus_study(lyric_paths) if lyric_paths else None
    if corpus is not None:
        expected = {r["record_id"] for r in ordered if r["media_kind"]=="lyrics"}
        if {r["record_id"] for r in corpus["observations"]} != expected:
            raise ValueError("corpus selection changed")
        for r in corpus["observations"]:
            verify(r["record_id"],r["report_sha256"])
            for d in r["advanced_sources"]:
                verify_derived(r["record_id"],d["schema"],d["report_sha256"])

    version_reports = []
    for seq in versions:
        kind = selection(seq[0])[0]
        r = version_study(kind,[selection(i)[1] for i in seq])
        if [v["record_id"] for v in r["versions"]] != [ordered[i-1]["record_id"] for i in seq]:
            raise ValueError("version selection changed")
        for v in r["archive"]["records"]:
            verify(v["record_id"],v["report_sha256"])
        for v in r["versions"]:
            if v["lyric_details"] is not None:
                for d in v["lyric_details"]["sources"]:
                    verify_derived(v["record_id"],d["schema"],d["report_sha256"])
        version_reports.append({"selection_indices":list(seq),"report":r})

    rhythm_reports = []
    for i,j,budget in rhythms:
        r = rhythm_study(selection(i)[1],selection(j)[1],pulses_per_line=budget)
        for index,kind in ((i,"lyrics"),(j,"audio")):
            if r["sources"][kind]["sha256"] != ordered[index-1]["source_sha256"]:
                raise ValueError("rhythm source changed")
        rhythm_reports.append({"selection_indices":[i,j],"report":r})

    observation = None
    if trials:
        observation = lightness_study(
            [(selection(i)[1],selection(j)[1],v) for i,j,v in trials],
            tolerance=tolerance,observation_kind=observation_kind)
        for row,(i,j,_) in zip(observation["trials"],trials,strict=True):
            if row["record_ids"] != [ordered[i-1]["record_id"],ordered[j-1]["record_id"]]:
                raise ValueError("observation selection changed")
        for r in observation["records"]:
            verify_derived(r["record_id"],"klone.icc_art_color_study.v1",r["report_sha256"])

    return {
        "schema":"klone.local_creative_studio.v1",
        "lab":lab,
        "multivariate_profiles":{
            "source_statistics_sha256":_digest(lab["statistics"]),
            "groups":[_profile(g) for g in lab["statistics"]["groups"]],
            "limitations":["Same complete nonconstant base features per group, equal weights; distances are descriptive and not comparable across groups. Correlated features can be redundant."],
        },
        "lyric_corpus":corpus,
        "version_studies":version_reports,
        "rhythm_scenarios":rhythm_reports,
        "lightness_observations":observation,
        "limitations":[
            "Explicit selection indices are one-based, not discovered paths or inferred links.",
            "Base multivariate profiles reuse lab statistics; optional studies reread inputs and compare source or report fingerprints.",
            "No atomic filesystem snapshot or authenticated provenance. Rhythm checks source hashes only.",
            "Finnish rhyme and syllable candidates, hypothetical rhythm densities and supplied judgments are not validated perception or artistic quality.",
            "No original media, file paths, network, active content, personal inference or production integration.",
        ],
    }


def render_studio(studio):
    lab = studio["lab"]
    doc = render_study(lab)
    section = ['<section id="studio"><h2>Creative Studio / V13.8</h2>',
               '<h3>Selection references</h3>',
               _table(("Index","Record"),[(s["selection_index"],s["record_id"])
                       for s in lab["archive"]["selections"]],"Explicit selected artworks"),
               '<h3>Multivariate base profiles</h3>']
    mv = studio["multivariate_profiles"]
    section.extend([_table(("Medium","Context","Records","Features","Pairs","Status"),
                    [(g["media_kind"],g["context"],g["record_count"],g["included_metrics"],
                      g["pair_count"],g["status"]) for g in mv["groups"]],"Group-specific distance spaces"),
                    _limits(mv["limitations"]),_details("Multivariate profiles",mv)])
    corpus = studio["lyric_corpus"]
    section.append('<h3>Finnish lyric corpus</h3>')
    if corpus is None:
        section.append("<p>No lyrics selected.</p>")
    else:
        section.extend([_table(("View","Features","Pairs","Status"),
                        [(v["view"],v["profile"]["included_metrics"],v["profile"]["pair_count"],
                          v["profile"]["status"]) for v in corpus["views"]],"Separate extent and relative views"),
                        _limits(corpus["limitations"]),_details("Complete corpus report",corpus)])
    for label,key in (("Version studies","version_studies"),("Hypothetical rhythm scenarios","rhythm_scenarios")):
        section.extend(["<h3>",_e(label),"</h3>"])
        if not studio[key]:
            section.append("<p>Not selected.</p>")
        for entry in studio[key]:
            r = entry["report"]
            summary = r["inventory"] if key=="version_studies" else r["scenario"]
            section.extend(["<article><p>Selections: ",_e(entry["selection_indices"]),"</p>",
                            _table(("Descriptor","Value"),summary.items(),"Study summary"),
                            _limits(r["limitations"]),_details("Complete study",entry),"</article>"])
    section.append("<h3>Supplied lightness judgments</h3>")
    observation = studio["lightness_observations"]
    if observation is None:
        section.append("<p>Not selected.</p>")
    else:
        section.extend(["<p>Declared origin: ",_e(observation["protocol"]["observation_kind"]),
                        "</p>",_table(("Trial","Delta L*","Descriptor","Judgment","Status"),
                        [(t["trial_index"],t["delta_second_minus_first_lstar"],t["descriptor_prediction"],
                          t["supplied_judgment"],t["status"]) for t in observation["trials"]],"Descriptive agreement"),
                        _limits(observation["limitations"]),_details("Complete observation report",observation)])
    section.extend(["<h3>Studio limitations</h3>",_limits(studio["limitations"]),"</section>"])
    footer = '<footer class="muted">KLONE V13.1 / Offline static report</footer>'
    if doc.count(footer)!=1 or doc.count("</nav>")!=1:
        raise ValueError("unexpected base report structure")
    return (doc.replace("</nav>",'<a href="#studio">Creative Studio</a></nav>',1)
               .replace(footer,"".join(section)+'<footer class="muted">KLONE V13.8 / Offline static report</footer>',1)
               .replace("<title>KLONE V13.1 | Extended creative laboratory</title>",
                        "<title>KLONE V13.8 | Creative Studio</title>",1))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--item",nargs=2,action="append",required=True,metavar=("KIND","PATH"))
    p.add_argument("--version",nargs="+",type=int,action="append",default=[])
    p.add_argument("--rhythm",nargs=3,type=int,action="append",default=[])
    p.add_argument("--trial",nargs=3,action="append",default=[])
    p.add_argument("--tolerance",type=float)
    p.add_argument("--observation-kind",choices=("synthetic","human_reported"))
    p.add_argument("--overview",action="store_true",help="Add the V14.1 artwork research overview.")
    a = p.parse_args(argv)
    try:
        studio = build_studio(a.item,versions=a.version,rhythms=a.rhythm,
                              trials=[(int(i),int(j),v) for i,j,v in a.trial],
                              tolerance=a.tolerance,observation_kind=a.observation_kind)
        if a.overview:
            from .creative_studio_overview import render_overview
            doc = render_overview(studio)
        else:
            doc = render_studio(studio)
    except (OSError,ValueError,EOFError,wave.Error,Image.DecompressionBombError) as exc:
        p.exit(2,"Creative Studio failed: "+str(exc)+"\n")
    print(doc)
    return 1 if any(studio["lab"][k]["status_counts"].get("failed",0)
                    for k in ("synthetic_validation","reference_validation")) else 0


if __name__ == "__main__":
    raise SystemExit(main())
