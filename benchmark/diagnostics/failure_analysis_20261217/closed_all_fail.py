#!/usr/bin/env python3
"""Area items where Gemini, Sol and Claude all fail (IoU < 0.5), for checking whether the gold is too strict (2026-12-20).
Writes closed_all_fail_area.csv and closed_all_fail_sheets/sheet_XX.png (gold green; Gemini blue, Sol orange, Claude violet).
Usage (repo root): .venv/bin/python benchmark/diagnostics/failure_analysis_20261217/closed_all_fail.py
"""
import csv, json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
HERE = Path(__file__).resolve().parent
sys.argv = [sys.argv[0], "none"]
import importlib.util
spec = importlib.util.spec_from_file_location("rd", HERE / "render.py"); rd = importlib.util.module_from_spec(spec); spec.loader.exec_module(rd)
from PIL import Image

C3 = ["Gemini", "Sol", "Claude"]
COL = {"Gemini": "#257de0", "Sol": "#f47230", "Claude": "#6a4ce2"}
LV = {"1": "direct", "2": "convert", "3": "relational"}
rows = [r for r in csv.DictReader(open(HERE / "item_tags.csv", encoding="utf-8")) if r["gold_type"] == "area"]
by = {}
for r in rows:
    if r["model"] in C3: by.setdefault(r["event_id"], {})[r["model"]] = r
fail = [e for e, d in by.items() if all(d[m]["tag"] != "ok" for m in C3)]
gold = rd.GOLD["new"]; tasks = rd.TASKS["new"][0]
out = []
for e in fail:
    d = by[e]; g = gold[e]
    ious = {m: float(d[m].get("iou") or 0) for m in C3}
    tags = [d[m]["tag"] for m in C3]
    pat = tags[0] if len(set(tags)) == 1 else ("mixed extent" if all(t in ("too_large", "too_small", "misaligned", "label") for t in tags) else "mixed")
    out.append({"event_id": e, "map": d["Gemini"]["map"], "difficulty": LV[d["Gemini"]["level"]], "best_closed_iou": round(max(ious.values()), 3),
                **{f"{m}_iou": round(ious[m], 3) for m in C3}, **{f"{m}_tag": d[m]["tag"] for m in C3},
                **{f"{m}_area_ratio": (round(float(d[m]["area_ratio"]), 2) if d[m].get("area_ratio") else "") for m in C3},
                "pattern": pat, "question": tasks[e]["question"], "review_decision": g.get("review_decision", ""),
                "review_notes": (g.get("review_notes") or "").replace("\n", " ")})
out.sort(key=lambda r: -r["best_closed_iou"])
with open(HERE / "closed_all_fail_area.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)

def draw3(ax, e, title):
    g = gold[e]; f = rd.TASKS["new"][1] / tasks[e]["image"]
    img = Image.open(f if f.exists() else rd.PKG / tasks[e]["image"]).convert("RGB"); W, H = img.size
    geoms = {m: rd.pred_geom(m, e) for m in C3}
    pts = list(g["geometry"]["coordinates"]) + [p for gg in geoms.values() if gg and gg.get("coordinates") for p in gg["coordinates"]]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    m_ = max(max(xs) - min(xs), max(ys) - min(ys), 0.04 * max(W, H)) * 0.25
    x0, x1 = max(0, min(xs) - m_), min(W, max(xs) + m_); y0, y1 = max(0, min(ys) - m_), min(H, max(ys) + m_)
    ax.imshow(img.crop((int(x0), int(y0), int(x1), int(y1))), extent=(x0, x1, y1, y0))
    def pl(c, col, ls, lw):
        c = list(c) + [c[0]]; ax.plot([p[0] for p in c], [p[1] for p in c], color=col, ls=ls, lw=lw)
    pl(g["geometry"]["coordinates"], "#0aac23", "-", 2.6)
    for m, gg in geoms.items():
        if gg and gg.get("coordinates"): pl(gg["coordinates"], COL[m], "--", 1.6)
    ax.set_xlim(x0, x1); ax.set_ylim(y1, y0); ax.set_xticks([]); ax.set_yticks([]); ax.set_title(title, fontsize=7, loc="left")

sd = HERE / "closed_all_fail_sheets"; sd.mkdir(exist_ok=True)
for s in range(0, len(out), 12):
    chunk = out[s:s + 12]
    fig, axes = plt.subplots(3, 4, figsize=(16, 12.5))
    for ax in axes.flat: ax.axis("off")
    for ax, r in zip(axes.flat, chunk):
        ax.axis("on")
        draw3(ax, r["event_id"], f"#{s + chunk.index(r) + 1} {r['event_id']} ({r['difficulty']})  best IoU {r['best_closed_iou']:.2f}\n"
              + "  ".join(f"{m[:2]} {r[m + '_iou']:.2f} {r[m + '_tag']}" for m in C3) + f"\n{r['question'][:80]}")
    fig.legend(handles=[Line2D([], [], color="#0aac23", lw=2.6, label="gold")] + [Line2D([], [], color=COL[m], ls="--", label=m) for m in C3],
               loc="lower center", ncol=4, frameon=False)
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(sd / f"sheet_{s // 12 + 1:02d}.png", dpi=110); plt.close(fig)
from collections import Counter
print(len(out), Counter(r["pattern"] for r in out), Counter(r["difficulty"] for r in out))
print(sum(r["best_closed_iou"] >= 0.4 for r in out), "with best IoU >= 0.4;", sum(r["best_closed_iou"] < 0.1 for r in out), "< 0.1")

# consensus check: the three closed predictions agree with each other (mean pairwise IoU >= 0.3) more than with the gold
import itertools, numpy as np
spec2 = importlib.util.spec_from_file_location("egp2", rd.PKG / "code/eval_geometry.py"); eg = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(eg)
for r in out:
    e = r["event_id"]; g = gold[e]; w, h = g["width"], g["height"]
    ms = [eg.to_mask(eg.validate(rd.pred_geom(m, e)), w, h) for m in C3 if rd.pred_geom(m, e)]
    pw = [np.logical_and(a, b).sum() / max(1, np.logical_or(a, b).sum()) for a, b in itertools.combinations(ms, 2)]
    r["closed_agreement_iou"] = round(float(np.mean(pw)), 3) if pw else ""
    r["consensus_off_gold"] = bool(pw) and np.mean(pw) >= 0.3 and np.mean(pw) > r["best_closed_iou"] + 0.15
with open(HERE / "closed_all_fail_area.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print("consensus_off_gold:", [(r["event_id"], r["closed_agreement_iou"], r["best_closed_iou"]) for r in out if r["consensus_off_gold"]])
