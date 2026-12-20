#!/usr/bin/env python3
"""Render gold (green) vs prediction (red) crops for tagged items.
  render.py check      -> check_sample/*.png + check_sample.csv (stratified random sample, seed 20261217)
  render.py gallery    -> fig_examples_area.png, fig_examples_line.png (examples listed in GALLERY)
"""
import csv, json, random, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PKG = ROOT / "benchmark/exports/eval_v2_20261119"
ns = {}
src = (ROOT / "benchmark/diagnostics/by_type_20261209/compute.py").read_text()
exec(src[src.index("MAIN = {"):src.index("ALL = {")], ns)
MAIN_NEW = {k: v.replace("final260_main_20261208", "final260_main_20261217") for k, v in ns["MAIN"].items()}
ALL = {**ns["SUPP"], **MAIN_NEW}
jl = lambda p: [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
GOLD = {"old": {g["event_id"]: g for g in jl(PKG / "gold/gold_polygon.jsonl")},
        "new": {g["event_id"]: g for g in jl(PKG / "z_croquis_rerun_20261217/gold_polygon_20261217.jsonl")}}
TASKS = {"old": ({t["event_id"]: t for t in jl(PKG / "tasks.jsonl")}, PKG),
         "new": ({t["event_id"]: t for t in jl(PKG / "final260_main_20261217/tasks.jsonl")}, PKG / "final260_main_20261217")}
rows = list(csv.DictReader(open(HERE / "item_tags.csv", encoding="utf-8")))
_pred = {}


def pred_geom(model, eid):
    if model not in _pred:
        _pred[model] = {p["event_id"]: p for p in json.load(open(PKG / f"{ALL[model]}.pred.json"))["predictions"]}
    return (_pred[model].get(eid) or {}).get("geometry")


def draw(ax, model, eid, title=None, pad=0.6):
    ver = "new" if model in MAIN_NEW else "old"
    f = TASKS[ver][1] / TASKS[ver][0][eid]["image"]
    g = GOLD[ver][eid]; img = Image.open(f if f.exists() else PKG / TASKS[ver][0][eid]["image"]).convert("RGB")
    W, H = img.size
    gc = g["geometry"]["coordinates"]; pg = pred_geom(model, eid)
    pts = list(gc) + (list(pg["coordinates"]) if pg and pg.get("coordinates") else [])
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys); m = max(w, h, 0.04 * max(W, H)) * pad
    x0, x1 = max(0, min(xs) - m), min(W, max(xs) + m); y0, y1 = max(0, min(ys) - m), min(H, max(ys) + m)
    ax.imshow(img.crop((int(x0), int(y0), int(x1), int(y1))), extent=(x0, x1, y1, y0))
    def poly(c, typ, col, ls):
        c = list(c) + ([c[0]] if typ == "polygon" else [])
        ax.plot([p[0] for p in c], [p[1] for p in c], color=col, lw=2, ls=ls)
    poly(gc, g["geometry"]["type"], "#0aac23", "-")
    if pg and pg.get("coordinates"):
        poly(pg["coordinates"], pg["type"], "#ec4647", "--")
    ax.set_xlim(x0, x1); ax.set_ylim(y1, y0); ax.set_xticks([]); ax.set_yticks([])
    if title: ax.set_title(title, fontsize=8, loc="left")


if sys.argv[1] == "check":
    random.seed(20261217)
    MAIN = list(ns["MAIN"])
    plan = {"too_large": 4, "too_small": 4, "misaligned": 4, "label": 6, "near_miss": 4, "wrong_place": 4,
            "too_short": 1, "too_long": 2, "offset": 3}
    out = HERE / "check_sample"; out.mkdir(exist_ok=True); sel = []
    for tag, k in plan.items():
        cand = [r for r in rows if r["model"] in MAIN and r["tag"] == tag]
        sel += random.sample(cand, min(k, len(cand)))
    with open(HERE / "check_sample.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh); wr.writerow(["n", "model", "event_id", "gold_type", "level", "auto_tag", "manual_ok", "note"])
        for i, r in enumerate(sel):
            fig, ax = plt.subplots(figsize=(5, 5))
            draw(ax, r["model"], r["event_id"], f"{i:02d} {r['model']} {r['event_id']} auto={r['tag']}")
            fig.savefig(out / f"{i:02d}_{r['tag']}.png", dpi=110, bbox_inches="tight"); plt.close(fig)
            wr.writerow([i, r["model"], r["event_id"], r["gold_type"], r["level"], r["tag"], "", ""])
    print(len(sel))

GALLERY = {
    "area": [("Gemini", "NC2-DS-013", "Right place, too large"), ("Sol", "MF0025", "Right place, too small"),
             ("Gemini", "MF0136", "Right place, offset/shape"), ("Sol", "NC2-SP-057", "Boxed the name label"),
             ("Qwen3.5-27B", "NC-WW1-048", "Near miss (another named place)"), ("Gemma", "MF0117", "Wrong place")],
    "line": [("Sol", "NC2-SP-048", "Too long"), ("Claude", "NC2-SP-007", "Neighbouring parallel street"),
             ("Claude", "NC2-PH-007", "Drew a box"), ("Gemma", "MF0050", "Wrong place")],
}
if sys.argv[1] == "gallery":
    for typ, ex in GALLERY.items():
        n = len(ex); cols = 3 if n == 6 else 4
        fig, axes = plt.subplots((n + cols - 1) // cols, cols, figsize=(3.4 * cols, 3.6 * ((n + cols - 1) // cols)))
        for ax, (m, e, lab) in zip(axes.flat, ex):
            draw(ax, m, e, f"{lab}\n{m} · {e}")
        fig.text(0.01, -0.01, "green = gold, red dashed = prediction", fontsize=8)
        fig.tight_layout(); fig.savefig(HERE / f"fig_examples_{typ}.png", dpi=170, bbox_inches="tight"); plt.close(fig)
    print("gallery ok")
