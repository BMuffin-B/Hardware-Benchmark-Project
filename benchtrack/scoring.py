"""Step 3 of the workflow: turn measurements into results, indices and scores.

The same functions are used by the dashboard when a user changes the weights,
so the pipeline and the dashboard cannot disagree on the method.

Method (also published in config/scoring.json):
  result      = sample-weighted mean of the accepted measurements of a test, using only the
                best kind of source available (rules.origin_priority: open data > demo > projected)
  efficiency  = performance result / power result (derived)
  test index  = 100 x result / reference part's result   (inverted if lower is better),
                capped at rules.index_cap so one ratio cannot dominate
  group score = mean of the part's test indices in that group
  overall     = weighted mean of the group scores; missing groups are left out
                and the remaining weights rescaled (marked 'partial')
  value       = (overall / price) / (reference overall / reference price) x 100
"""
from __future__ import annotations

from collections import defaultdict

GROUPS = ["gaming", "productivity", "efficiency"]


DEFAULT_PRIORITY = ["open-data", "review-approx", "generated", "projected"]


def best_source_only(ms: list[dict], priority: list[str]) -> list[dict]:
    """Keep only measurements from the highest-priority kind of source present."""
    rank = {o: i for i, o in enumerate(priority)}
    best = min(rank.get(m["data_origin"], len(rank)) for m in ms)
    return [m for m in ms if rank.get(m["data_origin"], len(rank)) == best]


def aggregate(measurements: list[dict], priority: list[str] | None = None) -> dict[tuple[str, str], dict]:
    priority = priority or DEFAULT_PRIORITY
    buckets: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for m in measurements:
        buckets[(m["component_id"], m["test_id"])].append(m)
    out = {}
    for key, all_ms in buckets.items():
        ms = best_source_only(all_ms, priority)
        n = sum(int(m["samples"]) for m in ms)
        out[key] = {
            "component_id": key[0], "test_id": key[1],
            "value": sum(float(m["value"]) * int(m["samples"]) for m in ms) / n,
            "samples": n, "measurements": len(ms),
            "first_date": min(m["test_date"] for m in ms), "last_date": max(m["test_date"] for m in ms),
            "data_origin": "projected" if all(m["data_origin"] == "projected" for m in ms)
            else ("mixed" if len({m["data_origin"] for m in ms}) > 1 else ms[0]["data_origin"]),
            "sources": " | ".join(sorted({m["source"] for m in ms})),
            "set_aside": len(all_ms) - len(ms),
        }
    return out


def add_derived(results: dict, derived: dict) -> None:
    by_comp = defaultdict(dict)
    for (cid, tid), r in results.items():
        by_comp[cid][tid] = r
    for cid, tests in by_comp.items():
        for did, d in derived.items():
            num, den = tests.get(d["numerator"]), tests.get(d["denominator"])
            if num and den and den["value"] > 0:
                results[(cid, did)] = {
                    "component_id": cid, "test_id": did,
                    "value": num["value"] / den["value"] * d["scale"],
                    "samples": min(num["samples"], den["samples"]),
                    "measurements": min(num["measurements"], den["measurements"]),
                    "first_date": min(num["first_date"], den["first_date"]),
                    "last_date": max(num["last_date"], den["last_date"]),
                    "data_origin": num["data_origin"] if num["data_origin"] == den["data_origin"] else "mixed",
                    "sources": f"derived: {d['numerator']} / {d['denominator']}", "set_aside": 0,
                }


def index_results(results: dict, all_tests: dict, catalog: dict, scoring: dict) -> list[dict]:
    """Return one row per (component, test) with its index against the reference part."""
    rows = []
    for (cid, tid), r in sorted(results.items()):
        t = all_tests[tid]
        ref_id = scoring["reference_parts"][catalog[cid]["category"]]["component_id"]
        ref = results.get((ref_id, tid))
        idx = None
        if ref and ref["value"] > 0 and t["group"] != "input":
            idx = 100 * r["value"] / ref["value"] if t["higher_is_better"] else 100 * ref["value"] / r["value"]
        cap = scoring["rules"]["index_cap"]
        rows.append({**r, "group": t["group"], "reference_id": ref_id,
                     "reference_value": ref["value"] if ref else None,
                     "index_uncapped": idx, "index": min(idx, cap) if idx is not None else None})
    return rows


def group_scores(indexed: list[dict]) -> dict[str, dict[str, float]]:
    acc: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in indexed:
        if r["index"] is not None and r["group"] in GROUPS:
            acc[r["component_id"]][r["group"]].append(r["index"])
    return {cid: {g: sum(v) / len(v) for g, v in groups.items()} for cid, groups in acc.items()}


def overall(groups: dict[str, float], weights: dict[str, float]) -> tuple[float | None, bool]:
    """Weighted mean of available group scores. Returns (score, partial)."""
    avail = {g: s for g, s in groups.items() if s is not None and weights.get(g, 0) > 0}
    wsum = sum(weights[g] for g in avail)
    if wsum == 0:
        return None, True
    partial = any(weights.get(g, 0) > 0 and groups.get(g) is None for g in GROUPS)
    return sum(weights[g] * s for g, s in avail.items()) / wsum, partial


def value_index(score: float | None, price: float | None, ref_score: float | None, ref_price: float | None):
    if not (score and price and ref_score and ref_price):
        return None
    return 100 * (score / price) / (ref_score / ref_price)


def price_for_value(comp: dict) -> float | None:
    """Only component MSRPs are comparable; whole-system prices (Macs) are not."""
    if comp.get("price_basis", "").startswith("component") and comp.get("msrp_usd"):
        return float(comp["msrp_usd"])
    return None


def score_components(indexed: list[dict], catalog: dict, scoring: dict, weights: dict | None = None) -> list[dict]:
    weights = weights or scoring["default_weights"]
    gs = group_scores(indexed)
    rows = []
    for cid, comp in catalog.items():
        g = gs.get(cid, {})
        if not g:
            continue
        score, partial = overall({k: g.get(k) for k in GROUPS}, weights)
        rows.append({"component_id": cid, "category": comp["category"],
                     **{f"{k}_score": g.get(k) for k in GROUPS},
                     "overall_score": score, "partial": partial})
    by_id = {r["component_id"]: r for r in rows}
    for r in rows:
        ref_id = scoring["reference_parts"][r["category"]]["component_id"]
        ref = by_id.get(ref_id)
        r["value_index"] = value_index(r["overall_score"], price_for_value(catalog[r["component_id"]]),
                                       ref["overall_score"] if ref else None,
                                       price_for_value(catalog[ref_id]) if ref else None)
    return rows
