"""Presentation-only overview for explicitly selected local artwork studies."""
from .local_creative_studio import render_studio
from .local_creative_lab_report import _e, _table

SECTIONS = (
    ("studio-selection","Selection references"),
    ("studio-multivariate","Multivariate base profiles"),
    ("studio-corpus","Finnish lyric corpus"),
    ("studio-versions","Version studies"),
    ("studio-rhythm","Hypothetical rhythm scenarios"),
    ("studio-lightness","Supplied lightness judgments"),
    ("studio-limitations","Studio limitations"),
)


def _once(doc, old, new):
    if doc.count(old) != 1:
        raise ValueError("unexpected legacy studio report structure")
    return doc.replace(old,new,1)


def render_overview(studio):
    """Add a summary and navigation without modifying any embedded JSON."""
    doc = render_studio(studio)
    lab = studio["lab"]
    inv = lab["archive"]["inventory"]
    rows = []
    for key,label in (("synthetic_validation","Synthetic numerical checks"),
                      ("reference_validation","Reference numerical checks")):
        counts = lab[key]["status_counts"]
        rows.append((label,counts.get("passed",0),counts.get("failed",0),
                     sum(v for k,v in counts.items() if k not in ("passed","failed"))))
    corpus = studio["lyric_corpus"]
    obs = studio["lightness_observations"]
    counts = [
        ("Selected artworks",inv["selection_count"]),
        ("Unique byte records",inv["unique_record_count"]),
        ("Repeated selections",inv["duplicate_selection_count"]),
        ("Lyric corpus records",None if corpus is None else corpus["inventory"]["unique_record_count"]),
        ("Version sequences",len(studio["version_studies"])),
        ("Rhythm scenarios",len(studio["rhythm_scenarios"])),
        ("Observation trials",None if obs is None else obs["inventory"]["trial_count"]),
    ]
    out = ['<section id="studio-overview"><h2>Research overview</h2>',
           '<p>Descriptive artwork research. No artistic quality score or verified human perception.</p>',
           '<div class="grid">']
    for label,value in counts:
        out.extend(['<div class="tile"><strong>',_e("Not selected" if value is None else value),
                    '</strong>',_e(label),'</div>'])
    out.extend(['</div>',_table(("Validation","Passed","Failed","Other"),rows,"Numerical checks only"),
                '<h3>Research availability</h3>'])
    availability = [(g["media_kind"],g["context"],g["record_count"],g["status"],
                     len(g["included_metrics"]),g["pair_count"])
                    for g in studio["multivariate_profiles"]["groups"]]
    out.append(_table(("Medium","Context","Records","Status","Features","Pairs"),
                      availability,"Base multivariate feature coverage"))
    if corpus is not None:
        out.append(_table(("Corpus view","Included features","Status"),
                          [(v["view"],len(v["profile"]["included_metrics"]),v["profile"]["status"])
                           for v in corpus["views"]],"Separate corpus feature spaces"))
    if studio["rhythm_scenarios"]:
        out.append(_table(("Selections","Pulse candidate BPM","Seconds per line","Timed lines","Total lines"),
                          [(r["selection_indices"],r["report"]["scenario"]["pulse_rate_candidate_bpm"],
                            r["report"]["scenario"]["hypothetical_seconds_per_line"],
                            r["report"]["summary"]["time_density_available_lines"],
                            r["report"]["summary"]["lyric_line_count"])
                           for r in studio["rhythm_scenarios"]],"Hypothetical rhythm densities, not alignment"))
    if obs is not None:
        s = obs["summary"]
        out.extend(['<p>Declared observation origin: ',_e(obs["protocol"]["observation_kind"]),
                    '. Origin is not independently verified.</p>',
                    _table(("Agreement","Disagreement","Unsure","Missing","Comparable"),
                           [(s["agreement_count"],s["disagreement_count"],s["unsure_count"],
                             s["missing_count"],s["comparable_count"])],"Supplied judgments, not accuracy estimates")])
    out.append('<nav aria-label="Studio research sections">')
    for ident,label in SECTIONS:
        out.append('<a href="#'+ident+'">'+_e(label)+'</a>')
        doc = _once(doc,'<h3>'+label+'</h3>','<h3 id="'+ident+'">'+label+'</h3>')
    out.append('</nav></section>')
    doc = _once(doc,'<title>KLONE V13.8 | Creative Studio</title>',
                '<title>KLONE V14.1 | Creative Studio overview</title>')
    doc = _once(doc,'<p class="muted">KLONE / V13.1</p>',
                '<p class="muted">KLONE / V14.1</p>')
    doc = _once(doc,'<h1>Extended creative laboratory</h1>','<h1>Creative Studio</h1>')
    doc = _once(doc,'<nav aria-label="Report sections">',
                '<nav aria-label="Report sections"><a href="#studio-overview">Overview</a>')
    doc = _once(doc,'<section id="inventory">',"".join(out)+'<section id="inventory">')
    doc = _once(doc,'<h2>Creative Studio / V13.8</h2>','<h2>Creative Studio / V14.1</h2>')
    return _once(doc,'KLONE V13.8 / Offline static report','KLONE V14.1 / Offline static report')
