"""Descriptive sensitivity of local written-form corpus statistics."""
from __future__ import annotations

import argparse
from collections import Counter
import math

from .local_lyric_archive_import import _prepare, _json
from .local_lyric_corpus_lexicon import _tokens, _distribution, _moving_ttr, MAX_DISTINCT_FORMS

METRICS = ("word_count", "distinct_word_forms", "type_token_ratio",
           "hapax_form_count", "hapax_form_fraction", "entropy_bits",
           "effective_vocabulary", "mean_of_text_moving_ttr")
MAX_OUTPUT_BYTES = 16 * 1024 * 1024


def _metrics(counts, moving):
    d = _distribution(counts)
    d["mean_of_text_moving_ttr"] = math.fsum(moving)/len(moving) if moving else None
    return {k:d[k] for k in METRICS}


def _xlog(x):
    return x*math.log2(x) if x else 0.0


def _delta(values, baseline):
    return {k:values[k]-baseline[k] if values[k] is not None and baseline[k] is not None
            else None for k in METRICS}


def _without(aggregate, local, baseline, total_xlog, moving_total, moving_n, moving):
    n = baseline["word_count"]-sum(local.values())
    v = baseline["distinct_word_forms"]
    h1 = baseline["hapax_form_count"]
    corrections = []
    for word,c in sorted(local.items()):
        old = aggregate[word]
        new = old-c
        if new<0:
            raise ValueError("inconsistent leave-one-out counts")
        v -= new==0
        h1 += int(new==1)-int(old==1)
        corrections.append(_xlog(new)-_xlog(old))
    entropy = None
    if n:
        entropy = (0.0 if v==1 else
                   math.log2(n)-math.fsum((total_xlog, math.fsum(corrections)))/n)
        # Only floating-point cancellation at the mathematical bounds is corrected.
        entropy = min(math.log2(v),max(0.0,entropy))
    m_n = moving_n-int(moving is not None)
    m_total = math.fsum((moving_total,-moving)) if moving is not None else moving_total
    return {"word_count":n,"distinct_word_forms":v,
            "type_token_ratio":v/n if n else None,
            "hapax_form_count":h1,"hapax_form_fraction":h1/v if v else None,
            "entropy_bits":entropy,"effective_vocabulary":2**entropy if entropy is not None else None,
            "mean_of_text_moving_ttr":min(1.0,max(0.0,m_total/m_n)) if m_n else None}


def _from_prepared(catalog, objects):
    statuses = {}
    for release in catalog["releases"]:
        if release["record_id"] is not None:
            statuses.setdefault(release["record_id"],Counter())[release["status"]] += 1
    all_counts = Counter()
    complete_any = Counter()
    complete_only = Counter()
    weighted = Counter()
    records = []
    all_moving, any_moving, only_moving, weighted_moving = [], [], [], []
    any_n = only_n = weighted_n = 0
    for digest,(data,expected) in sorted(objects.items()):
        record_id = "lyrics:"+digest
        words = _tokens(data)
        if len(words)!=expected:
            raise ValueError("inconsistent token count")
        counts = Counter(words)
        all_counts.update(counts)
        if len(all_counts)>MAX_DISTINCT_FORMS:
            raise ValueError("sensitivity form budget exceeded")
        status = statuses[record_id]
        weight = sum(status.values())
        moving = _moving_ttr(words)["mean_type_token_ratio"]
        records.append((record_id,counts,moving,status))
        weighted.update({w:c*weight for w,c in counts.items()})
        weighted_n += weight
        if moving is not None:
            all_moving.append(moving)
            weighted_moving.extend([moving]*weight)
        if status["complete"]:
            complete_any.update(counts)
            any_n += 1
            if moving is not None:
                any_moving.append(moving)
            if not status["partial"]:
                complete_only.update(counts)
                only_n += 1
                if moving is not None:
                    only_moving.append(moving)
    inv = catalog["inventory"]
    if (sum(all_counts.values())!=inv["unique_word_tokens"]
            or len(records)!=inv["unique_text_count"]
            or weighted_n!=inv["present_release_count"]):
        raise ValueError("inconsistent corpus accounting")
    baseline = _metrics(all_counts,all_moving)
    scenarios = {}
    for name,counts,moving,n in (
            ("all_unique",all_counts,all_moving,len(records)),
            ("any_complete_unique",complete_any,any_moving,any_n),
            ("complete_only_unique",complete_only,only_moving,only_n),
            ("present_release_weighted",weighted,weighted_moving,weighted_n)):
        values = _metrics(counts,moving)
        scenarios[name] = {"analysis_unit_count":n,"moving_ttr_defined_unit_count":len(moving),
                           "metrics":values,"delta_from_all_unique":_delta(values,baseline)}
    total_xlog = math.fsum(_xlog(c) for c in sorted(all_counts.values()))
    moving_total = math.fsum(all_moving)
    omissions = []
    for record_id,counts,moving,status in records:
        values = _without(all_counts,counts,baseline,total_xlog,moving_total,len(all_moving),moving)
        omissions.append({"omitted_record_id":record_id,"omitted_word_count":sum(counts.values()),
                          "supplied_statuses":sorted(status),"release_reference_count":sum(status.values()),
                          "remaining_metrics":values,"delta_from_all_unique":_delta(values,baseline)})
    ranges = {}
    for k in METRICS:
        values = [row["remaining_metrics"][k] for row in omissions
                  if row["remaining_metrics"][k] is not None]
        deltas = [row["delta_from_all_unique"][k] for row in omissions
                  if row["delta_from_all_unique"][k] is not None]
        ranges[k] = {"defined_count":len(values),"undefined_count":len(omissions)-len(values),
                     "minimum":min(values,default=None),"maximum":max(values,default=None),
                     "max_absolute_delta":max((abs(d) for d in deltas),default=None)}
    return {"schema":"klone.local_lyric_corpus_sensitivity.v1",
            "source_manifest_sha256":catalog["manifest_sha256"],"source_inventory":inv,
            "method":{"normalization":"V14.9 written forms",
                      "baseline":"all unique exact UTF-8 texts including partial",
                      "omission_unit":"one unique text with all its release references",
                      "moving_ttr_window_tokens":20,"moving_ttr_aggregation":"equal weight per eligible analysis unit",
                      "max_distinct_forms":MAX_DISTINCT_FORMS,
                      "entropy_method":"H=log2(N)-sum(c*log2(c))/N with sparse subtraction for omissions"},
            "scenarios":scenarios,"leave_one_out_ranges":ranges,"leave_one_out_records":omissions,
            "limitations":[
                "This is deterministic descriptive sensitivity, not confidence intervals, sampling inference or quality scores.",
                "Complete and partial labels are supplied by the owner, not validated.",
                "Any-complete retains mixed-status texts; complete-only excludes mixed and partial-only texts.",
                "Release weighting deliberately counts duplicate references and is not an independent-text sample.",
                "Exact-byte variants remain separate; no inferred family or chronology.",
                "Omissions remove one exact-byte text, not a whole related version family.",
                "Entropy subtraction can differ from direct computation by floating-point rounding.",
                "Undefined ratios and moving TTR remain null, not zero.",
                "No raw words, paths, release titles, network or source mutation. Hashes are not anonymization."]}


def sensitivity_study(manifest):
    return _from_prepared(*_prepare(manifest))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    a = p.parse_args(argv)
    try:
        raw = _json(sensitivity_study(a.manifest))
        if len(raw.encode("utf-8"))>MAX_OUTPUT_BYTES:
            raise ValueError("sensitivity output byte budget exceeded")
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Corpus sensitivity failed: "+str(exc)+"\n")
    print(raw,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
