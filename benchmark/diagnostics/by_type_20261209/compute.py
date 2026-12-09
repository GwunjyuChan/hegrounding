#!/usr/bin/env python3
"""Area items and line items scored separately on the final 260 items (2026-12-09).

Supervisor's comment: lines and areas should be reported separately; Lukaka decided to drop the
pooled score and report per-type tables only. No model calls: recomputed from existing predictions.

Area items (gold polygon / box, 185): IoU, hit@0.5, centre-in (point_in_region), Boundary IoU.
  Values are taken from the score_polygon.json files and re-checked from masks.
Line items (gold polyline, 75):
  - mean distance: symmetric average curve distance, (mean_{p in P} d(p, G) + mean_{g in G} d(g, P)) / 2
  - Hausdorff distance: max of the two directed maxima
    both in % of the image diagonal; curves resampled every 0.5 px (length-weighted)
  - buffer precision / recall / F1 at tolerance tau: share of predicted length within tau of the
    gold line / share of gold length within tau of the prediction; tau = the map's line rule
    half-width (battlefield 100 m, city 30 m, regional ~1% of the diagonal), plus x0.5 / x2 / x4
  - buffer IoU at the same widths (reference; x1 == the official score file IoU)
  A predicted polygon on a line item is scored by its outline (closed ring); no prediction ->
  distance infinite, P = R = F1 = IoU = 0.

Usage (repo root):  python3 benchmark/diagnostics/by_type_20261209/compute.py
"""
import csv
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.stats import fisher_exact, mannwhitneyu, wilcoxon

ROOT = Path(__file__).resolve().parents[3]
PKG = ROOT / "benchmark/exports/eval_v2_20261119"
M = ROOT / ".deploy/from_macmini_20261128/benchmark"
HERE = Path(__file__).resolve().parent
SEED, N_BOOT = 20261209, 10000
MULTS = (0.5, 1.0, 2.0, 4.0)
STEP = 0.5

MAIN = {"Gemini": "final260_main_20261208/runs/gemini-4-neon-low",
        "Sol": "final260_main_20261208/runs/gpt-6.2-sol",
        "Claude": "final260_main_20261208/runs/claude-opus-5-5",
        "Qwen3.5-27B": "final260_main_20261208/runs/qwen3.5-27b-4bit",
        "Gemma": "final260_main_20261208/runs/gemma-4-26b-q4"}
SUPP = {"Qwen3.8-27B": "final260_main_20261129/runs/qwen3.8-27b-4bit",
        "Qwen3.5-27B thinking": "qwen35_27b_20261204/scores/qwen3.5-27b-4bit.think",
        "Qwen3.5-9B": "qwen_size_scaling_20261130/scores/qwen3.5-9b-4bit",
        "Qwen3.5-2B": "qwen_size_scaling_20261130/scores/qwen3.5-2b-4bit",
        "OCR 基线": "ocr_baseline_20261203/scores/ocr-baseline",
        "OCR 基线（地图中心兜底）": "ocr_baseline_20261203/scores/ocr-baseline-centre",
        "OCR oracle": "ocr_baseline_20261203/scores/ocr-oracle"}
ALL = {**MAIN, **SUPP}


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


eg = load_mod("eval_geometry_pkg", PKG / "code/eval_geometry.py")


def jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


items = {r["event_id"]: r for r in csv.DictReader(open(ROOT / "benchmark/diagnostics/dataset_analysis_20261124/items_260.csv", encoding="utf-8"))}
mi = jl(ROOT / ".deploy/from_macmini_20261128/.deploy/difficulty_20261125/model_inputs_v2_20261119.jsonl")
ids = [r["event_id"] for r in mi if not r.get("excluded")]
assert len(ids) == 260 and set(ids) == set(items)
gold = {g["event_id"]: g for g in jl(PKG / "gold/gold_polygon.jsonl")}
eg.attach_line_rules(gold, eg.load_line_rules(M / "line_rules_v2_20261119.csv"))


# ------------------------------------------------------------------ curve geometry
def curve(geom):
    pts = np.asarray(geom["coordinates"], dtype=float)
    if geom["type"] == "polygon":
        pts = np.vstack([pts, pts[:1]])
    return pts


def sample(pts):
    if len(pts) == 1:
        return pts.copy()
    out = [pts[:1]]
    for a, b in zip(pts[:-1], pts[1:]):
        L = math.hypot(*(b - a))
        k = max(1, int(math.ceil(L / STEP)))
        t = (np.arange(1, k + 1) / k)[:, None]
        out.append(a + t * (b - a))
    return np.vstack(out)


def dist_to(samples, pts):
    """Exact distance from each sample point to the polyline pts."""
    if len(pts) == 1:
        return np.hypot(*(samples - pts[0]).T)
    best = np.full(len(samples), np.inf)
    A, B = pts[:-1], pts[1:]
    for s in range(0, len(samples), 4000):
        S = samples[s:s + 4000][:, None, :]
        AB = (B - A)[None]
        L2 = (AB ** 2).sum(-1)
        t = np.clip(((S - A[None]) * AB).sum(-1) / np.where(L2 > 0, L2, 1), 0, 1)
        D = np.hypot(*(S - (A[None] + t[..., None] * AB)).transpose(2, 0, 1))
        best[s:s + 4000] = D.min(1)
    return best


# ------------------------------------------------------------------ per item
def score_model(name, stem):
    sev = {e["event_id"]: e for e in json.load(open(PKG / f"{stem}.score_polygon.json"))["events"]}
    pred = {p["event_id"]: p for p in json.load(open(PKG / f"{stem}.pred.json"))["predictions"]}
    rows = {}
    for eid in ids:
        g, e = gold[eid], sev[eid]
        w, h = g["width"], g["height"]
        diag = math.hypot(w, h)
        gg = eg.validate(g["geometry"])
        ok = e["outcome"] == "scored"
        pg = eg.validate(pred[eid]["geometry"]) if ok else None
        r = {"event_id": eid, "gold_type": gg["type"], "pred_type": pg["type"] if pg else None,
             "has_pred": ok, "iou": float(e["iou"]), "level": int(items[eid]["level"]), "map": items[eid]["map"]}
        if gg["type"] == "polygon":
            r.update(hit=bool(e["hit@0.5"]), cin=bool(e.get("point_in_region")),
                     biou=float(e.get("boundary_iou") or 0.0))
            if ok:  # re-check IoU from masks
                G, P = eg.to_mask(gg, w, h), eg.to_mask(pg, w, h)
                u = np.logical_or(G, P).sum()
                assert abs((np.logical_and(G, P).sum() / u if u else 0) - r["iou"]) < 1e-9, (name, eid)
        else:
            tau = g["line_rule_px"]
            r["tau_px"], r["tau_pct"] = tau, 100 * tau / diag
            if ok:
                gc, pc = curve(gg), curve(pg)
                gs, ps = sample(gc), sample(pc)
                d_pg, d_gp = dist_to(ps, gc), dist_to(gs, pc)
                r["mean_dist_pct"] = 100 * (d_pg.mean() + d_gp.mean()) / 2 / diag
                r["hausdorff_pct"] = 100 * max(d_pg.max(), d_gp.max()) / diag
                for m in MULTS:
                    t = tau * m
                    P, R = float((d_pg <= t).mean()), float((d_gp <= t).mean())
                    r[f"P@{m}"], r[f"R@{m}"] = P, R
                    r[f"F1@{m}"] = 2 * P * R / (P + R) if P + R else 0.0
                    Gm = eg.to_mask(gg, w, h, line_half_width_px=t)
                    Pm = eg.to_mask(pg, w, h, line_half_width_px=t)
                    u = np.logical_or(Gm, Pm).sum()
                    r[f"IoU@{m}"] = float(np.logical_and(Gm, Pm).sum() / u) if u else 0.0
                assert abs(r["IoU@1.0"] - r["iou"]) < 1e-9, (name, eid, r["IoU@1.0"], r["iou"])
            else:
                r["mean_dist_pct"] = r["hausdorff_pct"] = math.inf
                for m in MULTS:
                    r[f"P@{m}"] = r[f"R@{m}"] = r[f"F1@{m}"] = r[f"IoU@{m}"] = 0.0
            r["within_tau"] = r["mean_dist_pct"] <= r["tau_pct"]
        rows[eid] = r
    print(name, "scored", file=sys.stderr)
    return rows


# ------------------------------------------------------------------ statistics
rng = np.random.default_rng(SEED)


def boot(v, fn):
    v = np.asarray(v, dtype=float)
    idx = rng.integers(0, len(v), size=(N_BOOT, len(v)))
    s = fn(v[idx])
    return [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))]


mean = lambda a: np.mean(a, axis=-1)
med = lambda a: np.median(a, axis=-1)


def summarise(rows):
    poly = [r for r in rows.values() if r["gold_type"] == "polygon"]
    line = [r for r in rows.values() if r["gold_type"] == "line"]
    s = {"area": {"n": len(poly), "n_no_pred": sum(not r["has_pred"] for r in poly)},
         "line": {"n": len(line), "n_no_pred": sum(not r["has_pred"] for r in line),
                  "n_pred_polygon": sum(r["pred_type"] == "polygon" for r in line)}}
    for k in ("iou", "hit", "cin", "biou"):
        v = [float(r[k]) for r in poly]
        s["area"][k] = {"mean": float(np.mean(v)), "ci": boot(v, mean)}
    for k in ("mean_dist_pct", "hausdorff_pct"):
        v = [min(r[k], 1e3) for r in line]  # no prediction -> 1000% (worse than any real distance)
        s["line"][k] = {"median": float(np.median(v)), "q1": float(np.percentile(v, 25)),
                        "q3": float(np.percentile(v, 75)), "ci": boot(v, med)}
    v = [float(r["within_tau"]) for r in line]
    s["line"]["within_tau"] = {"mean": float(np.mean(v)), "ci": boot(v, mean)}
    for m in MULTS:
        for k in ("P", "R", "F1", "IoU"):
            v = [r[f"{k}@{m}"] for r in line]
            s["line"][f"{k}@{m}"] = {"mean": float(np.mean(v)), "ci": boot(v, mean)}
    return s


def paired(a, b, key, kind):
    """a - b on the same items. kind 'mean': bootstrap CI of mean diff + sign-flip permutation p.
    kind 'dist': Wilcoxon signed-rank p on the distances (inf allowed; ranks of differences), median of a-b."""
    ks = [e for e in ids if a[e]["gold_type"] == ("polygon" if key in ("iou", "biou") else "line")]
    if kind == "mean":
        d = np.array([float(a[e][key]) - float(b[e][key]) for e in ks])
        flips = rng.choice([-1, 1], size=(N_BOOT, len(d)))
        p = (np.sum(np.abs((flips * d).mean(1)) >= abs(d.mean()) - 1e-12) + 1) / (N_BOOT + 1)
        return {"n": len(d), "diff": float(d.mean()), "ci": boot(d, mean), "p_perm": float(p)}
    x = np.array([a[e][key] for e in ks]); y = np.array([b[e][key] for e in ks])
    big = 1e3  # no prediction: worse than any real distance (all real < 200% of diagonal)
    x, y = np.where(np.isinf(x), big, x), np.where(np.isinf(y), big, y)
    d = x - y
    return {"n": len(d), "median_diff": float(np.median(d)), "p_wilcoxon": float(wilcoxon(x, y).pvalue)}


def strat_perm(vals, grp, maps, r):
    obs = vals[grp].mean() - vals[~grp].mean()
    idx = [np.where(maps == m)[0] for m in np.unique(maps)]
    g, cnt = grp.copy(), 0
    for _ in range(N_BOOT):
        for ix in idx:
            if len(ix) > 1:
                g[ix] = r.permutation(grp[ix])
        if abs(vals[g].mean() - vals[~g].mean()) >= abs(obs) - 1e-12:
            cnt += 1
    return (cnt + 1) / (N_BOOT + 1)


def cluster_boot(vals, grp, maps, r):
    um = np.unique(maps)
    idx = {m: np.where(maps == m)[0] for m in um}
    ds = []
    for _ in range(N_BOOT):
        ix = np.concatenate([idx[m] for m in r.choice(um, size=len(um))])
        g = grp[ix]
        if g.all() or (~g).all():
            continue
        ds.append(vals[ix][g].mean() - vals[ix][~g].mean())
    return [float(np.percentile(ds, 2.5)), float(np.percentile(ds, 97.5))]


def difficulty(rows):
    out = {}
    for split, f in {"A": lambda l: l == 3, "B": lambda l: l >= 2}.items():
        out[split] = {}
        for typ, metrics in {"polygon": ("iou", "hit", "cin"), "line": ("F1@1.0", "IoU@1.0", "mean_dist_pct")}.items():
            rs = [rows[e] for e in ids if rows[e]["gold_type"] == typ]
            grp = np.array([f(r["level"]) for r in rs])
            maps = np.array([r["map"] for r in rs])
            o = {"n": [int(grp.sum()), int((~grp).sum())]}
            for k in metrics:
                v = np.array([float(r[k]) for r in rs])
                a, b = v[grp], v[~grp]
                if k == "mean_dist_pct":
                    o[k] = {"g1_median": float(np.median(a)), "g0_median": float(np.median(b)),
                            "p_mwu": float(mannwhitneyu(np.where(np.isinf(a), 1e3, a), np.where(np.isinf(b), 1e3, b)).pvalue)}
                    continue
                rr = np.random.default_rng(SEED)
                d = {"g1": float(a.mean()), "g0": float(b.mean()), "diff": float(a.mean() - b.mean()),
                     "p_perm_map": strat_perm(v, grp, maps, rr), "ci_cluster": cluster_boot(v, grp, maps, rr)}
                if k in ("hit", "cin"):
                    d["p_fisher"] = float(fisher_exact([[int(a.sum()), int(len(a) - a.sum())], [int(b.sum()), int(len(b) - b.sum())]])[1])
                else:
                    d["p_mwu"] = float(mannwhitneyu(a, b).pvalue)
                o[k] = d
            out[split][typ] = o
    return out


if __name__ == "__main__":
    per = {n: score_model(n, s) for n, s in ALL.items()}
    res = {"meta": {"seed": SEED, "n_boot": N_BOOT, "multipliers": MULTS, "step_px": STEP,
                    "n": {"area": sum(eg.validate(gold[e]["geometry"])["type"] == "polygon" for e in ids),
                          "line": sum(eg.validate(gold[e]["geometry"])["type"] == "line" for e in ids)}},
           "summary": {n: summarise(r) for n, r in per.items()}, "paired": {}, "difficulty": {}}
    order = list(MAIN)
    for a, b in zip(order[:-1], order[1:]):
        res["paired"][f"{a} - {b}"] = {"area_iou": paired(per[a], per[b], "iou", "mean"),
                                       "line_F1": paired(per[a], per[b], "F1@1.0", "mean"),
                                       "line_iou": paired(per[a], per[b], "IoU@1.0", "mean"),
                                       "line_mean_dist": paired(per[a], per[b], "mean_dist_pct", "dist")}
    for a, b in (("Qwen3.5-27B", "Qwen3.8-27B"), ("Qwen3.5-27B thinking", "Qwen3.5-27B")):
        res["paired"][f"{a} - {b}"] = {"area_iou": paired(per[a], per[b], "iou", "mean"),
                                       "line_F1": paired(per[a], per[b], "F1@1.0", "mean"),
                                       "line_iou": paired(per[a], per[b], "IoU@1.0", "mean"),
                                       "line_mean_dist": paired(per[a], per[b], "mean_dist_pct", "dist")}
    for n in list(MAIN) + ["Qwen3.5-27B thinking"]:
        res["difficulty"][n] = difficulty(per[n])
        print(n, "difficulty done", file=sys.stderr)
    # line tau distribution
    lt = [per["Sol"][e]["tau_pct"] for e in ids if per["Sol"][e]["gold_type"] == "line"]
    res["meta"]["tau_pct_line"] = {"min": min(lt), "median": float(np.median(lt)), "max": max(lt)}
    cols = ["event_id", "gold_type", "level", "map", "pred_type", "has_pred", "iou", "hit", "cin", "biou", "tau_px", "tau_pct",
            "mean_dist_pct", "hausdorff_pct", "within_tau"] + [f"{k}@{m}" for m in MULTS for k in ("P", "R", "F1", "IoU")]
    with open(HERE / "item_metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model"] + cols)
        for n, rows in per.items():
            for e in ids:
                w.writerow([n] + [(round(v, 5) if isinstance(v, float) and math.isfinite(v) else v) for v in (rows[e].get(c) for c in cols)])
    (HERE / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("done", file=sys.stderr)
