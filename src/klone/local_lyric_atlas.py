"""Render an offline, descriptive atlas of explicitly selected local lyrics."""
from __future__ import annotations

import argparse
from html import escape
import json
import math

from .local_lyric_relationship_network import relationship_network, _digest

MAX_DIAGRAM_NODES = 24
MAX_DIAGRAMS = 20
MAX_TOTAL_DIAGRAM_NODES = 240
MAX_HTML_BYTES = 64 * 1024 * 1024

KINDS = {
    "same_written_word_sequence": ("Same written word sequence", "#126b59", ""),
    "same_lines_reordered": ("Same lines reordered", "#325fa4", "8 3"),
    "strict_line_multiset_containment": ("Strict line multiset containment", "#855500", "3 3"),
    "partial_line_overlap": ("Partial line overlap", "#7754a0", "9 3 2 3"),
    "phrase_overlap_only": ("Phrase overlap only", "#626b75", "2 5"),
}

STYLE = """
:root{color-scheme:light;--ink:#192735;--muted:#475569;--line:#d4dde7}
*{box-sizing:border-box}body{font:16px/1.55 system-ui,sans-serif;color:var(--ink);background:#f1f5f9;margin:0}
main{max-width:1100px;margin:auto;padding:1rem}header,section{background:white;border:1px solid var(--line);border-radius:12px;padding:1rem;margin:0 0 1rem}
h1,h2,h3{line-height:1.25}h1{font-size:1.8rem}h2{font-size:1.35rem}h3{font-size:1.1rem}
a{color:#214d91;text-underline-offset:3px}a:focus-visible,summary:focus-visible{outline:3px solid #215cae;outline-offset:3px}
nav{display:flex;flex-wrap:wrap;gap:.7rem;margin-top:1rem}.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:.7rem}
.tile{padding:.75rem;border:1px solid var(--line);border-radius:8px}.tile strong{display:block;font-size:1.5rem}.note{color:var(--muted)}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;text-align:left}th,td{border-bottom:1px solid var(--line);padding:.45rem;vertical-align:top}th{background:#f1f5f9}
svg{display:block;width:100%;max-width:500px;height:auto;margin:1rem auto}figure{margin:0}figcaption{color:var(--muted)}
.legend{display:flex;flex-wrap:wrap;gap:.6rem 1.1rem}.legend svg{display:inline-block;width:40px;margin:0 .35rem 0 0;vertical-align:middle}
code,pre{overflow-wrap:anywhere}pre{white-space:pre-wrap;font-size:.85rem}summary{cursor:pointer}details{margin:.5rem 0}ul{padding-left:1.4rem}
@media(max-width:500px){main{padding:.5rem}header,section{padding:.75rem}td,th{padding:.35rem}}
"""


def _e(value):
    return escape(str(value),quote=True)


def _table(headers, rows):
    head="".join("<th scope=\"col\">"+_e(x)+"</th>" for x in headers)
    body="".join("<tr>"+"".join("<td>"+x+"</td>" for x in row)+"</tr>" for row in rows)
    return '<div class="scroll"><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></div>'


def _link(record_id, labels):
    label=labels[record_id]
    return f'<a href="#record-{label}">{label}</a>'


def _fraction(v):
    return "Undefined" if v is None else f"{100*v:.1f}%"


def _line(x1,y1,x2,y2,kind):
    _,color,dash=KINDS[kind]
    extra=f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}"'
            f' stroke="{color}" stroke-width="2"{extra}/>')


def _diagram(component,edges,labels,number):
    ids=component["record_ids"]
    n=len(ids)
    coords={r:(200+153*math.cos(2*math.pi*i/n-math.pi/2),
               200+153*math.sin(2*math.pi*i/n-math.pi/2)) for i,r in enumerate(ids)}
    parts=[f'<figure><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" role="img" aria-labelledby="diagram-{number}-title">',
           f'<title id="diagram-{number}-title">Component {number}: {n} records, {len(edges)} direct links</title>']
    for e in edges:
        a,b=e["record_ids"]
        parts.append(_line(*coords[a],*coords[b],e["kind"]))
    for r,(x,y) in coords.items():
        parts.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="17" fill="#ffffff" stroke="#263b50" stroke-width="1.5"/>')
        parts.append(f'<text x="{x:.3f}" y="{y+4:.3f}" text-anchor="middle" font-size="9" fill="#192735">{labels[r]}</text>')
    parts.append('</svg><figcaption>Circular layout only; position and distance are not similarity scores. Containment direction is shown in the edge table.</figcaption></figure>')
    return "".join(parts)


def render_atlas(network):
    """Render a trusted in-process V14.5 network; never infer new relationships."""
    labels={r["record_id"]:f'R{i:04d}' for i,r in enumerate(network["records"],1)}
    s=network["summary"]
    nav=[("summary","Overview"),("components","Components"),("equivalence","Exact groups"),
         ("edges","Direct links"),("records","Records"),("scope","Scope"),("evidence","Evidence")]
    parts=['<!doctype html><html lang="en"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
           '<title>KLONE V14.6 Lyric Atlas</title><style>'+STYLE+'</style></head><body><main>',
           '<header><h1>KLONE V14.6 Lyric Atlas</h1><p>Local written-text relationships, not inferred song families or chronology.</p><nav aria-label="Report sections">']
    parts.extend(f'<a href="#{i}">{name}</a>' for i,name in nav)
    parts.append('</nav></header><section id="summary"><h2>Overview</h2><div class="tiles">')
    for k,label in (("record_count","Unique texts"),("direct_edge_count","Direct links"),
                    ("connected_component_count","Components"),("isolated_nonempty_count","Isolated nonempty"),
                    ("empty_record_count","Empty"),("within_component_nonedge_pair_count","Indirect-only pairs")):
        parts.append(f'<div class="tile"><strong>{s[k]}</strong>{label}</div>')
    inv=network["source_index_inventory"]
    parts.append(f'</div><p>Selections: {inv["selection_count"]}; exact-byte duplicates: {inv["duplicate_selection_count"]}. No source was merged or deleted.</p>')
    parts.append(_table(("Relationship","Count"),((_e(v[0]),str(s["edge_kind_counts"].get(k,0))) for k,v in KINDS.items())))
    parts.append('</section><section id="components"><h2>Connected components</h2><p>Connectivity alone is not equivalence. A missing direct edge is not proof of unrelated meaning.</p><div class="legend">')
    for k,(name,_,__) in KINDS.items():
        parts.append('<span><svg viewBox="0 0 40 12" aria-hidden="true">'+_line(0,6,40,6,k)+'</svg>'+_e(name)+'</span>')
    parts.append('</div>')
    membership={r:i for i,c in enumerate(network["components"],1) for r in c["record_ids"]}
    grouped={i:[] for i in range(1,len(network["components"])+1)}
    for edge in network["edges"]:
        grouped[membership[edge["record_ids"][0]]].append(edge)
    diagrams=nodes=omitted=0
    for i,c in enumerate(network["components"],1):
        n=c["record_count"]
        parts.append(f'<h3 id="component-{i}">Component {i}</h3><p>{n} records; {c["direct_edge_count"]} direct links; {c["nonedge_pair_count"]} missing direct links; density {_fraction(c["direct_edge_fraction"])}.</p>')
        if n<=MAX_DIAGRAM_NODES and diagrams<MAX_DIAGRAMS and nodes+n<=MAX_TOTAL_DIAGRAM_NODES:
            parts.append(_diagram(c,grouped[i],labels,i))
            diagrams+=1
            nodes+=n
        else:
            parts.append('<p class="note">Diagram omitted by display budget; all records and links remain in the tables and evidence.</p>')
            omitted+=1
        parts.append('<p>Members: '+", ".join(_link(r,labels) for r in c["record_ids"])+'</p>')
    if not membership:
        parts.append('<p>No linked components.</p>')
    parts.append(f'<p>Diagrams rendered: {diagrams}; omitted: {omitted}.</p>')
    parts.append('</section><section id="equivalence"><h2>Exact normalized equivalence groups</h2>')
    for key,title in (("normalized_word_sequence","Same normalized word sequence"),("normalized_line_multiset","Same normalized line multiset")):
        parts.append('<h3>'+title+'</h3>')
        groups=network["equivalence_groups"][key]
        if not groups:
            parts.append('<p>None.</p>')
        else:
            parts.append('<ul>'+''.join('<li>'+', '.join(_link(r,labels) for r in g)+'</li>' for g in groups)+'</ul>')
    parts.append('</section><section id="edges"><h2>Direct links</h2><p>Coverage refers to the first or second record respectively. Containment arrow means subset to superset, not time direction.</p>')
    def edge_rows():
        for e in network["edges"]:
            a,b=e["record_ids"]
            m=e["overlap"]["normalized_lines"]
            d=e["contained_to_container"]
            direction=" — " if d is None else _link(d[0],labels)+" &rarr; "+_link(d[1],labels)
            yield (_link(a,labels),_link(b,labels),_e(KINDS[e["kind"]][0]),
                   _fraction(m["first_coverage"]),_fraction(m["second_coverage"]),direction)
    parts.append(_table(("First","Second","Relationship","First line coverage","Second line coverage","Containment"),edge_rows()))
    parts.append('</section><section id="records"><h2>Record inventory</h2><p>Record labels are assigned by sorted source digest, not title or creation time.</p>')
    empty=set(network["empty_record_ids"])
    selections={r:[] for r in labels}
    for sel in network["selections"]:
        selections[sel["record_id"]].append(sel["selection_index"])
    def record_rows():
        for r in network["records"]:
            rid=r["record_id"]
            label=labels[rid]
            status=("Empty" if rid in empty else f"Component {membership[rid]}" if rid in membership else "Isolated nonempty")
            yield (f'<span id="record-{label}">{label}</span>',_e(status),str(r["candidate_degree"]),
                   _e(", ".join(map(str,selections[rid]))),'<code>'+_e(r["source"]["sha256"])+'</code>')
    parts.append(_table(("Record","Status","Degree","Selection indices","Source SHA-256"),record_rows()))
    parts.append('</section><section id="scope"><h2>Scope and limitations</h2><ul>')
    parts.extend('<li>'+_e(x)+'</li>' for x in network["limitations"])
    parts.append('</ul><p>Diagram caps: '+str(MAX_DIAGRAM_NODES)+' nodes per component, '+str(MAX_DIAGRAMS)+' diagrams, '+str(MAX_TOTAL_DIAGRAM_NODES)+' total diagram nodes. Tables are complete.</p>')
    parts.append('</section><section id="evidence"><h2>Complete machine-readable evidence</h2><p>Canonical network SHA-256: <code>'+_digest(network)+'</code></p><details><summary>Show complete V14.5 JSON</summary><pre>')
    parts.append(_e(json.dumps(network,ensure_ascii=False,indent=2,allow_nan=False)))
    parts.append('</pre></details></section></main></body></html>\n')
    result="".join(parts)
    if len(result.encode("utf-8"))>MAX_HTML_BYTES:
        raise ValueError("atlas HTML byte budget exceeded")
    return result


def build_atlas(paths):
    return render_atlas(relationship_network(paths))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("lyrics",nargs="+")
    a=p.parse_args(argv)
    try:
        html=build_atlas(a.lyrics)
    except (OSError,ValueError) as exc:
        p.exit(2,"Lyric atlas failed: "+str(exc)+"\n")
    print(html,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
