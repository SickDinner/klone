"""Render selected local literary research reports without rerunning analyzers."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from html import escape
import hashlib
import json
import math
from pathlib import Path
import stat

from .local_lyric_archive_import import _prepare, _unique_keys, _json
from .local_literary_observatory import _digest
from .local_lyric_style_study import METRICS

SCHEMAS = {
    "profiles": "klone.local_lyric_research_profiles.v1",
    "relations": "klone.local_lyric_word_relations.v1",
    "versions": "klone.local_lyric_version_discovery.v1",
    "style": "klone.local_lyric_style_study.v1",
    "rhythm": "klone.local_lyric_written_rhythm.v1",
    "evidence": "klone.local_lyric_evidence_review.v1",
}
MAX_REPORT_BYTES=32*1024*1024
MAX_TOTAL_BYTES=96*1024*1024
MAX_OUTPUT_BYTES=32*1024*1024
LABELS=dict(zip(METRICS,("Sanat","Sanamuodot","Entropia","MATTR-20",
    "Sanaa/rivi","Säkeistöä/100 sanaa","Yksilölliset muodot (osuus)",
    "Sisäriimiehdokkaat (osuus)","Loppuriimiehdokkaat (osuus)",
    "Yksi perusmuotoehdokas (osuus)")))
ASSESSMENTS={
    "direction_consistent_in_tested_scenarios":"Suunnaltaan johdonmukainen",
    "small_descriptive_association":"Pieni kuvaileva yhteys",
    "direction_sensitive":"Suuntaherkkä",
    "weighting_sensitive":"Painotusherkkä",
    "limited_support":"Rajallinen tuki",
    "insufficient_defined_evidence":"Riittämätön evidenssi",
}
STATUS={"complete":"Kokonainen (ilmoitettu)","partial":"Osittainen","missing":"Puuttuu"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _read(path, remaining):
    p=Path(path)
    _require(stat.S_ISREG(p.stat().st_mode),"expected regular local report")
    limit=min(MAX_REPORT_BYTES,remaining)
    with p.open("rb") as f:
        raw=f.read(limit+1)
    _require(len(raw)<=limit,"studio input byte budget exceeded")
    def invalid(_):
        raise ValueError("nonfinite JSON number")
    data=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique_keys,parse_constant=invalid)
    _require(isinstance(data,dict),"invalid studio report")
    return data,raw


def _same(a,b):
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)


def _validate(catalog,objects,reports):
    ids=["lyrics:"+d for d in sorted(objects)]
    inv=catalog["inventory"]
    for name,r in reports.items():
        _require(r["schema"]==SCHEMAS[name] and
                 r["source_manifest_sha256"]==catalog["manifest_sha256"] and
                 r["source_inventory"]==inv,"studio report source mismatch: "+name)
        m=r["method"]
        _require(not any(m.get(k,False) for k in ("include_metadata","include_terms",
                 "include_words","include_phrases","terms_disclosed","include_lines")),
                 "studio requires private summary reports: "+name)
        if name!="evidence":
            rows=r["profiles"] if name=="profiles" else r["records"]
            _require([x["record_id"] for x in rows]==ids,"studio record mismatch: "+name)
    p,l,v,s,y,e=(reports[k] for k in SCHEMAS)
    _require(e["source_report_digests"]=={"style":_digest(s),"rhythm":_digest(y)},
             "studio evidence digest mismatch")
    _require(s["source_report_digests"]["profiles"]==_digest(p) and
             s["source_report_digests"]["versions"]==_digest(v),
             "studio style digest mismatch")
    _require(p["method"]["native"]==l["method"]["native"]==s["method"]["native"]==e["method"]["native"],
             "studio native mode mismatch")
    _require(l["method"]["within_line_window"]==s["method"]["within_line_window"] and
             l["method"]["line_end_max_stanza_distance"]==s["method"]["line_end_max_stanza_distance"],
             "studio relation scope mismatch")
    expected=[{k:x[k] for k in ("selection_index","status","record_id")} for x in catalog["releases"]]
    _require(p["release_index"]==v["release_index"]==expected,"studio release index mismatch")
    refs=defaultdict(list)
    for x in expected:
        if x["record_id"] is not None:
            refs[x["record_id"]].append(x["selection_index"])
    group_for={}
    for c in v["components"]:
        members=c["record_ids"]
        _require(len(members)==c["record_count"] and len(members)>=2 and
                 members==sorted(set(members)),"studio component mismatch")
        for rid in members:
            _require(rid in ids and rid not in group_for,"studio component member mismatch")
            group_for[rid]=members[0]
    pairs=set()
    degrees=Counter()
    for row in v["candidate_pairs"]:
        a,b=row["record_ids"]
        _require(a in group_for and b in group_for and a<b and
                 group_for[a]==group_for[b] and (a,b) not in pairs,"studio edge mismatch")
        pairs.add((a,b))
        degrees.update((a,b))
    _require(set(degrees)==set(group_for) and len(pairs)==v["summary"]["selected_pair_count"],
             "studio edge accounting mismatch")
    for rid,a,b,c,d,f in zip(ids,p["profiles"],l["records"],v["records"],s["records"],y["records"]):
        n=objects[rid[7:]][1]
        _require(n==a["lexicon"]["word_count"]==b["word_count"]==c["word_count"]
                 ==d["metrics"]["word_count"]==f["word_count"],"studio token mismatch")
        _require(a["release_selection_indices"]==c["release_selection_indices"]==refs[rid]
                 and d["group_id"]==group_for.get(rid,rid)
                 and c["selected_degree"]==degrees[rid],"studio join mismatch")
        _require(a["structure"]["lyric_line_count"]==c["lyric_line_count"]==f["lyric_line_count"]
                 and a["structure"]["stanza_count"]==f["stanza_count"],"studio structure mismatch")
        for scope,key in (("within_line","internal_rhyme_fraction"),("line_end","line_end_rhyme_fraction")):
            q=b["scopes"][scope]["written_rhyme"]
            num=sum(q[k] for k in ("one_nucleus","two_nuclei","three_or_more_nuclei"))
            den=num+q["no_match"]
            _require(_same(d["metrics"][key],num/den if den else None),"studio rhyme mismatch")
    _require(len(e["correlations"])==len(s["scenarios"]["equal_text"]["correlations"])
             ==len(s["scenarios"]["equal_candidate_group"]["correlations"])==45,
             "studio correlation inventory mismatch")
    for row,a,b in zip(e["correlations"],s["scenarios"]["equal_text"]["correlations"],
                        s["scenarios"]["equal_candidate_group"]["correlations"]):
        _require(row["metrics"]==a["metrics"]==b["metrics"] and
                 _same(row["equal_text_r"],a["pearson_r"]) and _same(row["equal_group_r"],b["pearson_r"])
                 and row["text_support_count"]==a["defined_unit_count"]
                 and row["group_support_count"]==b["defined_unit_count"]
                 and row["assessment"] in ASSESSMENTS,"studio correlation mismatch")
    _require(dict(Counter(x["assessment"] for x in e["correlations"]))==e["summary"]["assessment_counts"],
             "studio assessment accounting mismatch")
    return ids


def _number(v):
    if v is None:
        return "—"
    _require(type(v) in (int,float) and math.isfinite(v),"invalid studio numeric field")
    return str(v) if type(v) is int else format(v,".5f").rstrip("0").rstrip(".")


def _table(headers,rows):
    return ("<div class='scroll'><table><thead><tr>"+
            "".join("<th>"+escape(h)+"</th>" for h in headers)+"</tr></thead><tbody>"+
            "".join("<tr>"+"".join("<td>"+v+"</td>" for v in row)+"</tr>" for row in rows)+
            "</tbody></table></div>")


def _render(catalog,reports,ids,receipt,include_metadata):
    p,l,v,s,y,e=(reports[k] for k in SCHEMAS)
    inv=catalog["inventory"]
    index={rid:i for i,rid in enumerate(ids,1)}
    titles=defaultdict(list)
    if include_metadata:
        for x in catalog["releases"]:
            if x["record_id"] is not None:
                titles[x["record_id"]].append(x["title"])
    def name(rid):
        base="Teksti "+str(index[rid])
        if titles[rid]:
            base+=" · "+" / ".join(dict.fromkeys(titles[rid]))
        return escape(base)
    def link(rid):
        return "<a href='#text-"+str(index[rid])+"'>"+name(rid)+"</a>"
    sections=[]
    def section(key,title,body):
        sections.append((key,title,body))
    section("coverage","Aineisto",_table(("Mittari","Luku"),[
        (label,_number(inv[k])) for k,label in (
            ("release_count","Julkaisut"),("present_release_count","Tekstilliset julkaisut"),
            ("unique_text_count","Yksilölliset tekstit"),("duplicate_text_references","Duplikaattiviitteet"),
            ("unique_word_tokens","Sanaesiintymät"))])+
        _table(("Tila","Julkaisut"),[(STATUS[k],_number(inv["status_counts"][k])) for k in STATUS])+
        "<p>Osittainen ei tarkoita varmennettua kokonaisuutta. Puuttuvaa ei korvata nollatekstillä.</p>")
    rows=[]
    details=[]
    for a,b,c,d,f in zip(p["profiles"],l["records"],v["records"],s["records"],y["records"]):
        rid=a["record_id"]
        m=d["metrics"]
        rows.append((link(rid),_number(m["word_count"]),_number(m["distinct_forms"]),
                     _number(m["mattr20"]),_number(f["primary_complete_line_distribution"]["median"]),
                     _number(c["selected_degree"])))
        metrics=[(escape(LABELS[k]),_number(m[k])) for k in METRICS]
        metrics.extend((label,_number(value)) for label,value in (
            ("Rivit",f["lyric_line_count"]),("Säkeistöt",f["stanza_count"]),
            ("Kokonaan arvioidut rivit",f["complete_line_count"]),
            ("Tavumäärän mediaani",f["primary_complete_line_distribution"]["median"]),
            ("Tasaiset rivisiirtymät (osuus)",f["primary_transitions"]["equal_fraction"]),
            ("Julkaisuviitteet",len(a["release_selection_indices"])),
            ("Versioehdokasaste",c["selected_degree"])))
        details.append("<article id='text-"+str(index[rid])+"'><h3>"+name(rid)+"</h3>"+
                       "<p><code>"+escape(rid)+"</code> · Ryhmä: "+link(d["group_id"])+"</p>"+
                       _table(("Mittari","Arvo"),metrics)+"<a href='#profiles'>Takaisin profiileihin</a></article>")
    section("profiles","Tekstiprofiilit",_table(("Teksti","Sanat","Muodot","MATTR","Tavumediaani","Suhteet"),rows))
    section("details","Yksittäiset tekstit","".join(details) or "<p>Ei tekstejä.</p>")
    section("versions","Versioehdokkaat","<p>Kirjoitettu samankaltaisuus ei osoita kronologiaa tai varmaa versioperhettä.</p>"+
        _table(("Teksti A","Teksti B","Luokka","Sana-Jaccard"),[
            (link(x["record_ids"][0]),link(x["record_ids"][1]),escape(x["kind"]),
             _number(x["overlap"]["words"]["multiset_jaccard"])) for x in v["candidate_pairs"]]))
    section("rhythm","Riimit ja rytmi","<p>Kirjoitetun tekstin ehdokkaita, ei äänen tai lausunnan mittauksia.</p>"+
        _table(("Sijainti","Riimiehdokkaat","Ei osumaa","Ei arviota"),[
            (label,_number(sum(l["summary"]["scopes"][key]["written_rhyme"][k] for k in
              ("one_nucleus","two_nuclei","three_or_more_nuclei"))),
             _number(l["summary"]["scopes"][key]["written_rhyme"]["no_match"]),
             _number(l["summary"]["scopes"][key]["written_rhyme"]["unestimated"]))
            for key,label in (("within_line","Rivin sisällä"),("line_end","Rivien lopuissa"))])+
        _table(("Tavutusmittari","Ensisijainen","Vaihtoehtoinen"),[
            (label,_number(e["rhythm_sensitivity"][key]["primary"]),_number(e["rhythm_sensitivity"][key]["alternate"]))
            for key,label in (("estimated_syllables","Tavuja"),("complete_line_mean","Rivin keskiarvo"),
               ("complete_line_median","Rivin mediaani"),("equal_transition_fraction","Tasaiset siirtymät (osuus)"))]))
    section("style","Tyylitutkimus",_table(("Mittari","Tekstikeskiarvo","Ryhmäkeskiarvo"),[
        (escape(LABELS[k]),_number(s["scenarios"]["equal_text"]["distributions"][k]["mean"]),
         _number(s["scenarios"]["equal_candidate_group"]["distributions"][k]["mean"])) for k in METRICS]))
    section("evidence","Evidenssi","<p>Poistokokeiden vaihteluvälit eivät ole luottamusvälejä. Luokat ovat kuvailevia heuristiikkoja.</p>"+
        _table(("Mittaripari","Teksti-r","Ryhmä-r","Poistojen min","Poistojen max","Arvio"),[
            (escape(" / ".join(LABELS[k] for k in x["metrics"])),_number(x["equal_text_r"]),
             _number(x["equal_group_r"]),_number(x["leave_one_defined_group_out"]["minimum"]),
             _number(x["leave_one_defined_group_out"]["maximum"]),escape(ASSESSMENTS[x["assessment"]]))
            for x in e["correlations"]])+
        "<p>Avoimet kysymykset: aineiston täydellisyys, ääntäminen, musiikillinen ajoitus, kontekstuaalinen lemmatisointi ja vertailukorpukset.</p>")
    section("releases","Julkaisuindeksi",_table(("Valinta","Nimi","Tila","Teksti"),[
        (_number(x["selection_index"]),escape(x["title"]) if include_metadata else "—",
         STATUS[x["status"]],link(x["record_id"]) if x["record_id"] is not None else "—")
        for x in catalog["releases"]]))
    section("receipt","Lähdejälki","<p>Paikallisten tiedostojen tiivisteet ja tarkistetut liitokset; eivät allekirjoituksia eivätkä itsenäinen tieteellinen validointi.</p><pre>"+
            escape(_json(receipt))+"</pre>")
    return ("""<!doctype html><html lang="fi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>KLONE V16.8 · Creative Research Studio</title><style>
body{font:16px system-ui,sans-serif;background:#101722;color:#e5eaf2;margin:1rem;max-width:90rem}
a{color:#9dc7f4}nav{display:flex;flex-wrap:wrap;gap:.8rem}section{margin:2rem 0}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{padding:.55rem;text-align:left;border-bottom:1px solid #344154;overflow-wrap:anywhere}
th{background:#202d40}article{border-top:2px solid #344154;padding:1rem 0}
code,pre{overflow-wrap:anywhere;white-space:pre-wrap}h1,h2,h3{line-height:1.25}
</style></head><body><h1>KLONE V16.8 · Creative Research Studio</h1>
<p>Paikallinen kirjallisuustutkimus. Ei esteettisiä pisteitä, tekijäpäätelmiä eikä verkkohakuja.</p><nav>"""+
            "".join("<a href='#"+k+"'>"+t+"</a>" for k,t,_ in sections)+"</nav>"+
            "".join("<section id='"+k+"'><h2>"+t+"</h2>"+b+"</section>" for k,t,b in sections)+
            "</body></html>\n")


def build_studio(manifest,report_paths,*,include_metadata=False):
    _require(type(include_metadata) is bool,"invalid metadata flag")
    _require(set(report_paths)==set(SCHEMAS),"six named reports required")
    catalog,objects=_prepare(manifest)
    reports={}
    hashes={}
    remaining=MAX_TOTAL_BYTES
    for name in SCHEMAS:
        r,raw=_read(report_paths[name],remaining)
        remaining-=len(raw)
        reports[name]=r
        hashes[name]={"file_sha256":hashlib.sha256(raw).hexdigest(),"canonical_sha256":_digest(r)}
    try:
        ids=_validate(catalog,objects,reports)
        receipt={"schema":"klone.local_creative_research_studio.v1",
                 "source_manifest_sha256":catalog["manifest_sha256"],"source_inventory":catalog["inventory"],
                 "include_metadata":include_metadata,"report_digests":hashes,
                 "checks":["common_manifest_and_inventory","record_and_release_join",
                           "canonical_style_and_evidence_links","written_rhyme_agreement",
                           "correlation_agreement"],"analyzers_rerun":False}
        doc=_render(catalog,reports,ids,receipt,include_metadata)
    except (KeyError,TypeError,IndexError,AttributeError,OverflowError) as exc:
        raise ValueError("invalid studio report fields") from exc
    _require(len(doc.encode("utf-8"))<=MAX_OUTPUT_BYTES,"studio output byte budget exceeded")
    return doc


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    for name in SCHEMAS:
        p.add_argument("--"+name,required=True)
    p.add_argument("--include-metadata",action="store_true")
    a=p.parse_args(argv)
    try:
        doc=build_studio(a.manifest,{k:getattr(a,k) for k in SCHEMAS},include_metadata=a.include_metadata)
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Creative Research Studio failed: "+str(exc)+"\n")
    print(doc,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
