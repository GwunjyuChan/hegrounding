#!/usr/bin/env python3
"""Build the static eval results page, 2026-12-09 version: area items and line items reported separately, no pooled score.

Changes from the 12-03 page:
  - main table split into an area table (185 items: IoU, hit@0.5, centre-in, Boundary IoU) and a line table
    (75 items: mean curve distance, Hausdorff, buffer precision / recall / F1 at tau, buffer IoU as reference,
    width sweep); no 260-item pooled IoU anywhere
  - main-table Qwen is Qwen3.5-27B 4bit, non-thinking (12-08 decision); Qwen3.8-27B moves to the supplementary rows,
    Qwen3.5-27B thinking is added there
  - grouped view: difficulty as two binary splits (B main, A), category, scale; per type; tests from by_type_20261209
  - item browser: per-type metrics
No model calls. Run from the repo root:  python3 benchmark/gui/results_20261209/build_results.py
Inputs
  benchmark/gui/results_20261203/dist/results_20261203.json   12-03 page data (events, texts, images, language ablation)
  benchmark/diagnostics/by_type_20261209/{item_metrics.csv,results.json}   per-type metrics (compute.py)
  benchmark/exports/eval_v2_20261119/**/{*.pred.json,*.score_polygon.json}  predictions and raw replies
Output: benchmark/gui/results_20261209/dist/{results.html,results_20261209.json}
"""
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT = HERE / "dist"
DATA_NAME = "results_20261209.json"
PREV = ROOT / "benchmark/gui/results_20261203/dist/results_20261203.json"
BT = ROOT / "benchmark/diagnostics/by_type_20261209"
PKG = ROOT / "benchmark/exports/eval_v2_20261119"
# page name -> (name in by_type results, run stem)
MODELS = {"Gemini": ("Gemini", "final260_main_20261208/runs/gemini-4-neon-low"),
          "Sol": ("Sol", "final260_main_20261208/runs/gpt-6.2-sol"),
          "Claude": ("Claude", "final260_main_20261208/runs/claude-opus-5-5"),
          "Qwen3.5-27B": ("Qwen3.5-27B", "final260_main_20261208/runs/qwen3.5-27b-4bit"),
          "Gemma": ("Gemma", "final260_main_20261208/runs/gemma-4-26b-q4"),
          "Qwen3.8-27B": ("Qwen3.8-27B", "final260_main_20261129/runs/qwen3.8-27b-4bit"),
          "Qwen3.5-27B thinking": ("Qwen3.5-27B thinking", "qwen35_27b_20261204/scores/qwen3.5-27b-4bit.think"),
          "Qwen3.5-9B": ("Qwen3.5-9B", "qwen_size_scaling_20261130/scores/qwen3.5-9b-4bit"),
          "Qwen3.5-2B": ("Qwen3.5-2B", "qwen_size_scaling_20261130/scores/qwen3.5-2b-4bit"),
          "OCR": ("OCR 基线", "ocr_baseline_20261203/scores/ocr-baseline")}
MAIN = ["Gemini", "Sol", "Claude", "Qwen3.5-27B", "Gemma"]
N_BOOT, SEED = 10000, 0
rng = np.random.default_rng(SEED)

prev = json.loads(PREV.read_text(encoding="utf-8"))
res = json.load(open(BT / "results.json", encoding="utf-8"))
im = {}
for r in csv.DictReader(open(BT / "item_metrics.csv", encoding="utf-8")):
    im[(r["model"], r["event_id"])] = r


def f(v):
    if v in ("", "None", None):
        return None
    if v in ("True", "False"):
        return v == "True"
    x = float(v)
    return None if math.isinf(x) else round(x, 4)


def boot_mean(v):
    v = np.asarray(v, dtype=float)
    s = v[rng.integers(0, len(v), size=(N_BOOT, len(v)))].mean(1)
    return [round(float(np.percentile(s, 2.5)), 4), round(float(np.percentile(s, 97.5)), 4)]


def boot_med(v):
    v = np.asarray(v, dtype=float)
    s = np.median(v[rng.integers(0, len(v), size=(N_BOOT, len(v)))], 1)
    return [round(float(np.percentile(s, 2.5)), 4), round(float(np.percentile(s, 97.5)), 4)]


def geo_center(g):
    pts = np.asarray(g["coordinates"], dtype=float)
    if g["type"] == "polygon":
        x, y = pts[:, 0], pts[:, 1]
        x1, y1 = np.roll(x, -1), np.roll(y, -1)
        cr = x * y1 - x1 * y
        a = cr.sum() / 2
        if abs(a) > 1e-9:
            return [round(float(((x + x1) * cr).sum() / (6 * a)), 2), round(float(((y + y1) * cr).sum() / (6 * a)), 2)]
    if g["type"] == "line" and len(pts) > 1:
        seg = np.hypot(*np.diff(pts, axis=0).T)
        if seg.sum() > 0:
            c = ((pts[:-1] + pts[1:]) / 2 * seg[:, None]).sum(0) / seg.sum()
            return [round(float(c[0]), 2), round(float(c[1]), 2)]
    return [round(float(pts[:, 0].mean()), 2), round(float(pts[:, 1].mean()), 2)]


events = prev["events"]
ids = [e["id"] for e in events]
for page, (bt, stem) in MODELS.items():
    sev = {e["event_id"]: e for e in json.load(open(PKG / f"{stem}.score_polygon.json"))["events"]}
    prd = {p["event_id"]: p for p in json.load(open(PKG / f"{stem}.pred.json"))["predictions"]}
    for e in events:
        eid = e["id"]
        r, s, p = im[(bt, eid)], sev[eid], prd.get(eid, {})
        assert abs(float(r["iou"]) - s["iou"]) < 1e-4, (page, eid)
        ok = s["outcome"] == "scored"
        status = (p.get("geometry") or {}).get("type") if ok else ("none" if s["outcome"] == "false_abstention" else "unparseable")
        geom = p.get("geometry") if ok else None
        m = {"status": status, "geom": geom, "raw": (p.get("raw") or "")[:600], "center": geo_center(geom) if geom else None}
        if e["gold_type"] == "polygon":
            m.update(score=f(r["iou"]), iou=f(r["iou"]), biou=f(r["biou"]), cin=f(r["cin"]))
            if geom:
                c, g = m["center"], e["gold_center"]
                m["dist_pct"] = round(100 * math.hypot(c[0] - g[0], c[1] - g[1]) / math.hypot(e["w"], e["h"]), 4)
        else:
            m.update(score=f(r["F1@1.0"]), f1=f(r["F1@1.0"]), p=f(r["P@1.0"]), r=f(r["R@1.0"]), iou=f(r["iou"]),
                     mean_dist=f(r["mean_dist_pct"]), haus=f(r["hausdorff_pct"]), within=f(r["within_tau"]))
        e.setdefault("new_models", {})[page] = m
for e in events:
    e["models"] = e.pop("new_models")
    if e["gold_type"] == "line":
        e["tau_pct"] = f(im[("Sol", e["id"])]["tau_pct"])

# summary (from by_type results.json)
summary = {}
for page, (bt, _) in MODELS.items():
    summary[page] = res["summary"][bt]

# grouped data
B = lambda e: "不直达" if e["level"] >= 2 else "直达"
A = lambda e: "需关系推理" if e["level"] == 3 else "不需关系推理"
GROUPS = {"难度 B": (B, ["直达", "不直达"]), "难度 A": (A, ["不需关系推理", "需关系推理"]),
          "类别": (lambda e: e["category4"], ["武装冲突", "社会政治", "灾害", "公共卫生"]),
          "尺度": (lambda e: e["scale"], ["局地", "区域", "国家"])}
groups = {}
for gname, (key, order) in GROUPS.items():
    data = {}
    for page in MODELS:
        for val in order:
            for sub, typ in (("面状", "polygon"), ("线状", "line")):
                sub_e = [e for e in events if key(e) == val and e["gold_type"] == typ]
                if not sub_e:
                    continue
                ms = [e["models"][page] for e in sub_e]
                c = {"n": len(sub_e), "no_pred": sum(m["geom"] is None for m in ms)}
                if typ == "polygon":
                    for k in ("iou", "cin", "biou"):
                        v = [float(m[k] or 0) for m in ms]
                        c[k] = [round(float(np.mean(v)), 4), boot_mean(v)]
                    v = [float((m["iou"] or 0) >= 0.5) for m in ms]
                    c["hit"] = [round(float(np.mean(v)), 4), boot_mean(v)]
                else:
                    for k in ("f1", "within", "iou"):
                        v = [float(m[k] or 0) for m in ms]
                        c[k] = [round(float(np.mean(v)), 4), boot_mean(v)]
                    v = [1e3 if m["mean_dist"] is None else m["mean_dist"] for m in ms]
                    md = float(np.median(v))
                    c["mean_dist"] = [round(md, 4) if md < 999 else None, boot_med(v)]
                data[f"{page}|{val}|{sub}"] = c
    groups[gname] = {"order": order, "data": data}

page_names = {v[0]: k for k, v in MODELS.items()}
diff = {page_names[k]: v for k, v in res["difficulty"].items()}
paired = {" − ".join(page_names[x] for x in k.split(" - ")): v for k, v in res["paired"].items()}
lang = prev["lang_ablation"]
for t in lang["tables"].values():
    for r in t:
        if r["model"] == "Qwen":
            r["model"] = "Qwen3.8-27B"

data = {"built": "2026-12-09", "package": prev["package"], "models": list(MODELS), "main_models": MAIN,
        "model_ids": {k: v[1].split("/")[-1] for k, v in MODELS.items()}, "summary": summary, "groups": groups,
        "difficulty": diff, "paired": paired, "meta": res["meta"], "events": events, "lang_ablation": lang,
        "supplementary": prev["supplementary"], "n_boot": N_BOOT}
OUT.mkdir(exist_ok=True)
(OUT / DATA_NAME).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
(OUT / "results.html").write_text((HERE / "template.html").read_text(encoding="utf-8").replace("__DATA_URL__", DATA_NAME), encoding="utf-8")
for fn in ("results.html", DATA_NAME):
    print(fn, (OUT / fn).stat().st_size, hashlib.sha256((OUT / fn).read_bytes()).hexdigest())
