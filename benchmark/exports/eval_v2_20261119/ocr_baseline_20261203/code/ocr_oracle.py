#!/usr/bin/env python3
"""Diagnostic only (uses the gold, NOT a baseline): OCR oracle upper bound (2026-12-03).

For each of the 260 questions, among all de-duplicated OCR text boxes of its map, pick the one with the highest IoU
against the gold (scored with eval_geometry.score_event and the same per-map line rule). Only boxes whose bounding box
touches the gold's bounding box (expanded by the line half-width) are tried; others have IoU 0. The chosen boxes are
then written as {"type": "box"} replies and scored with the unchanged pipeline. It shows how far "box the right
printed label" can go at best.
Run from benchmark/exports/eval_v2_20261119: ../../../.venv/bin/python ocr_baseline_20261203/code/ocr_oracle.py
"""
import importlib.util, json, subprocess, sys
from pathlib import Path
sys.path.insert(0, "code")
import eval_geometry as eg

spec = importlib.util.spec_from_file_location("ob", "ocr_baseline_20261203/code/ocr_baseline.py")
ob = importlib.util.module_from_spec(spec); spec.loader.exec_module(ob)
O = ob.O
ids = ob.IDS.read_text().split()
tasks = {t["event_id"]: t for t in map(json.loads, open(ob.TASKS, encoding="utf-8")) if t}
gold = eg.attach_line_rules(eg.load_gold_jsonl("gold/gold_polygon.jsonl"), eg.load_line_rules("line_rules.csv"))
rows, cache = [], {}
for e in ids:
    t, g = tasks[e], gold[e]
    stem = Path(t["image"]).stem
    cache.setdefault(stem, ob.load_ocr(stem))
    geom = eg.validate(g["geometry"])
    xs = [p[0] for p in geom["coordinates"]]; ys = [p[1] for p in geom["coordinates"]]
    pad = g.get("line_rule_px") or 0
    gb = [min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad]
    best = (0.0, None)
    for o in cache[stem]:
        b = o["bbox"]
        if b[2] < gb[0] or b[0] > gb[2] or b[3] < gb[1] or b[1] > gb[3]:
            continue
        pred = {"type": "polygon", "coordinates": [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]]}
        r = eg.score_event(g["geometry"], pred, g["width"], g["height"], metres_per_px=g.get("metres_per_px"),
                           line_rule_px=g.get("line_rule_px"), line_rule=g.get("line_rule"))
        if r["iou"] > best[0]:
            best = (r["iou"], o)
    W, H = t["width"], t["height"]
    if best[1] is not None:
        x1, y1, x2, y2 = best[1]["bbox"]
        raw = json.dumps({"type": "box", "bbox": [round(x1 / W * 1000, 3), round(y1 / H * 1000, 3), round(x2 / W * 1000, 3), round(y2 / H * 1000, 3)]})
    else:
        raw = json.dumps({"type": "none"})
    rows.append({"event_id": e, "model": "ocr-oracle", "raw": raw})
raw = O / "runs/ocr-oracle.raw.jsonl"
raw.write_text("".join(json.dumps(r) + "\n" for r in rows))
pred = O / "scores/ocr-oracle.pred.json"
subprocess.run([sys.executable, "code/convert_predictions.py", "--raw", str(raw), "--tasks", str(ob.TASKS), "--out", str(pred)], check=True, stdout=subprocess.DEVNULL)
import csv
level = {r["event_id"]: int(r["level"]) for r in csv.DictReader(open(ob.LEVELS, encoding="utf-8"))}
ev = ob.ss.run_eval(pred, O / "scores/ocr-oracle.score_polygon.json")
m = ob.ss.metrics(ev, ids, level)
res = json.load(open(O / "scores/results_ocr_baseline_20261203.json"))
res["diagnostic_ocr_oracle"] = m
(O / "scores/results_ocr_baseline_20261203.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
for k in ("all", "level1", "level2", "level3", "polygon", "line"):
    print(k, {x: m[k][x] for x in ("n", "mean_iou", "hit@0.5", "center_in")})
