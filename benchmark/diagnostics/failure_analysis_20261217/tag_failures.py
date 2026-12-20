#!/usr/bin/env python3
"""Failure taxonomy on the final 260 items, area and line items tagged separately (2026-12-17).

No model calls: every tag comes from existing predictions, gold geometry, the OCR text boxes of the
OCR baseline (ocr_cache) and the difficulty labels in items_260.csv.

Area items (gold polygon/box, 185). Let G, P be the gold and predicted masks.
  ok            IoU >= 0.5
  no_answer     model answered "none" (false_abstention)
  format        output unparseable or not a valid geometry (invalid_prediction)
  label         failed, and the prediction is basically one printed word box (IoU with an OCR text box
                >= 0.3), mostly outside the gold (precision < 0.5), lying near the target (centroid within NEAR gold diameters): it boxed the name
                label instead of the map feature
  too_large     overlaps, covers >= 50% of the gold, but its area is > 2x the gold
  too_small     overlaps, >= 50% of it lies inside the gold, but its area is < 0.5x the gold
  misaligned    overlaps otherwise (offset / wrong shape, size within 0.5x..2x or neither containment)
  near_miss     no overlap, centroid within NEAR gold equivalent diameters of the gold centroid
  wrong_place   no overlap and farther away
Line items (gold polyline, 75), from item_metrics.csv (tau = map line rule):
  ok            F1@tau >= 0.5
  no_answer / format   as above
  too_short     P@tau >= 0.5, R@tau < 0.5  (on the line, but only part of it)
  too_long      R@tau >= 0.5, P@tau < 0.5  (covers the line, plus detours / extra length)
  offset        F1@4tau >= 0.5  (right corridor, but 1-4 tau away)
  wrong_place   F1@4tau < 0.5
  drew_box      failed and the prediction is a polygon/box rather than a line (checked before the
                rules below; column drew_area flags boxes on every line item, failed or not)
  Manual check (check_sample.csv) showed "offset" is mostly a neighbouring parallel or crossing street /
  road, not a shifted copy of the right one.

Update 2026-12-20: the five main models use the 12-17 main table (final260_main_20261217: Z0002/Z0009/Z0010
re-run on the Becker Croquis map with Lukaka's new gold, gold/line rules from z_croquis_rerun_20261217, line
metrics from by_type_20261217). Supplementary models were not re-run on those 3 items and keep the old map, old gold
and their old tags. The Croquis map had no OCR cache, so it was OCRed with the same vision_ocr binary into
ocr_cache_extra/ (the frozen ocr_baseline cache is untouched).

Usage (repo root):  .venv/bin/python benchmark/diagnostics/failure_analysis_20261217/tag_failures.py
"""
import csv
import importlib.util
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
PKG = ROOT / "benchmark/exports/eval_v2_20261119"
HERE = Path(__file__).resolve().parent
NEAR = 3.0
LABEL_IOU = 0.3

spec = importlib.util.spec_from_file_location("egp", PKG / "code/eval_geometry.py")
eg = importlib.util.module_from_spec(spec); spec.loader.exec_module(eg)
spec = importlib.util.spec_from_file_location("bt", ROOT / "benchmark/diagnostics/by_type_20261209/compute.py")
# compute.py runs on import; only reuse its model table by parsing it lazily
src = (ROOT / "benchmark/diagnostics/by_type_20261209/compute.py").read_text()
ns = {}
exec(src[src.index("MAIN = {"):src.index("ALL = {")], ns)
MAIN, SUPP = {k: v.replace("final260_main_20261208", "final260_main_20261217") for k, v in ns["MAIN"].items()}, ns["SUPP"]
SUPP = {k: v for k, v in SUPP.items() if k not in ("OCR oracle",)}
ALL = {**MAIN, **SUPP}

jl = lambda p: [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
items = {r["event_id"]: r for r in csv.DictReader(open(ROOT / "benchmark/diagnostics/dataset_analysis_20261124/items_260.csv", encoding="utf-8"))}
ids = sorted(items)
GOLD = {"old": {g["event_id"]: g for g in jl(PKG / "gold/gold_polygon.jsonl")},
        "new": {g["event_id"]: g for g in jl(PKG / "z_croquis_rerun_20261217/gold_polygon_20261217.jsonl")}}
TASKS = {"old": ({t["event_id"]: t for t in jl(PKG / "tasks.jsonl")}, PKG),
         "new": ({t["event_id"]: t for t in jl(PKG / "final260_main_20261217/tasks.jsonl")}, PKG / "final260_main_20261217")}
gold = GOLD["old"]
tasks = {t["event_id"]: t for t in jl(PKG / "tasks.jsonl")}
metrics = {}
for r in csv.DictReader(open(ROOT / "benchmark/diagnostics/by_type_20261209/item_metrics.csv", encoding="utf-8")):
    if r["model"] not in MAIN: metrics[(r["model"], r["event_id"])] = r
for r in csv.DictReader(open(ROOT / "benchmark/diagnostics/by_type_20261217/item_metrics.csv", encoding="utf-8")):
    metrics[(r["model"], r["event_id"])] = r

_ocr, _ocrt = {}, {}
_ml = {r["event_id"]: r for r in json.load(open(PKG / "ocr_baseline_20261203/scores/match_log.json"))}
import difflib, re, unicodedata
def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()
def sim(c, o):  # same rule as ocr_baseline.py
    if c == o: return 1.0
    if re.search(rf"(?:^| ){re.escape(c)}(?: |$)", o): return 0.9
    if len(c.replace(" ", "")) < 5: return 0.0
    return difflib.SequenceMatcher(None, c, o).ratio()
def named_in_pred(eid, pb):
    """OCR words inside the predicted box that match a place name from the question or passage."""
    stem = Path(tasks[eid]["image"]).stem
    if stem not in _ocrt:
        f = PKG / f"ocr_baseline_20261203/ocr_cache/{stem}.json"
        o = json.load(open(f if f.exists() else HERE / f"ocr_cache_extra/{stem}.json"))
        _ocrt[stem] = [(ob["bbox"], norm(ob["text"])) for ob in o["observations"]]
    ml = _ml.get(eid, {})
    cands = list(dict.fromkeys((ml.get("question_candidates") or []) + (ml.get("passage_candidates") or [])))
    hits = []
    for b, t in _ocrt[stem]:
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        if pb[0] <= cx <= pb[2] and pb[1] <= cy <= pb[3]:
            for c in cands:
                if sim(c, t) >= 0.8 and c not in hits: hits.append(c)
    return "|".join(hits)
def ocr_boxes(eid):
    stem = Path(tasks[eid]["image"]).stem
    if stem not in _ocr:
        f = PKG / f"ocr_baseline_20261203/ocr_cache/{stem}.json"
        o = json.load(open(f if f.exists() else HERE / f"ocr_cache_extra/{stem}.json"))
        _ocr[stem] = [ob["bbox"] for ob in o["observations"]]
    return _ocr[stem]


def bbox_iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def mask_centroid(M):
    ys, xs = np.nonzero(M)
    return (xs.mean(), ys.mean()) if len(xs) else (np.nan, np.nan)


def tag_area(eid, ev, pg):
    g = gold[eid]; w, h = g["width"], g["height"]
    gg = eg.validate(g["geometry"])
    G = eg.to_mask(gg, w, h); P = eg.to_mask(pg, w, h)
    ag, ap, inter = int(G.sum()), int(P.sum()), int(np.logical_and(G, P).sum())
    iou = inter / (ag + ap - inter) if ag + ap - inter else 0.0
    gd = math.sqrt(4 * ag / math.pi)                 # gold equivalent diameter
    gc, pc = mask_centroid(G), mask_centroid(P)
    dist = math.hypot(gc[0] - pc[0], gc[1] - pc[1]) if ap else math.inf
    rec, prec = inter / ag if ag else 0, inter / ap if ap else 0
    ratio = ap / ag if ag else math.inf
    xs = [p[0] for p in pg["coordinates"]]; ys = [p[1] for p in pg["coordinates"]]
    pb = [min(xs), min(ys), max(xs), max(ys)]
    lab = max((bbox_iou(pb, b) for b in ocr_boxes(eid)), default=0.0)
    d = dict(iou=iou, area_ratio=ratio, prec=prec, rec=rec, dist_gd=dist / gd if gd else math.inf,
             dist_pct=100 * dist / math.hypot(w, h), label_iou=lab,
             names_in_pred=named_in_pred(eid, pb) if iou < 0.5 and inter == 0 else "")
    if iou >= 0.5: t = "ok"
    elif lab >= LABEL_IOU and prec < 0.5 and d["dist_gd"] <= NEAR: t = "label"
    elif inter > 0:
        if rec >= 0.5 and ratio > 2: t = "too_large"
        elif prec >= 0.5 and ratio < 0.5: t = "too_small"
        else: t = "misaligned"
    elif d["dist_gd"] <= NEAR: t = "near_miss"
    else: t = "wrong_place"
    return t, d


def tag_line(model, eid):
    m = metrics[(model, eid)]
    f = lambda k: float(m[k]) if m[k] not in ("", None) else 0.0
    P, R, F, F4 = f("P@1.0"), f("R@1.0"), f("F1@1.0"), f("F1@4.0")
    d = dict(P=P, R=R, F1=F, F1_4=F4, mean_dist_pct=m["mean_dist_pct"], drew_area=m["pred_type"] == "polygon")
    if F >= 0.5: t = "ok"
    elif d["drew_area"]: t = "drew_box"
    elif P >= 0.5 and R < 0.5: t = "too_short"
    elif R >= 0.5 and P < 0.5: t = "too_long"
    elif F4 >= 0.5: t = "offset"
    else: t = "wrong_place"
    return t, d


rows = []
for model, stem in ALL.items():
    ver = "new" if model in MAIN else "old"
    gold = GOLD[ver]; tasks = TASKS[ver][0]
    sev = {e["event_id"]: e for e in json.load(open(PKG / f"{stem}.score_polygon.json"))["events"]}
    pred = {p["event_id"]: p for p in json.load(open(PKG / f"{stem}.pred.json"))["predictions"]}
    for eid in ids:
        e, g = sev[eid], gold[eid]
        gtype = eg.validate(g["geometry"])["type"]
        base = dict(model=model, main=model in MAIN, event_id=eid, gold_type="area" if gtype == "polygon" else "line",
                    level=int(items[eid]["level"]), cue=items[eid]["cue_final"], map=items[eid]["map"],
                    category=items[eid]["category"], outcome=e["outcome"])
        if e["outcome"] == "false_abstention":
            rows.append({**base, "tag": "no_answer"}); continue
        if e["outcome"] != "scored":
            rows.append({**base, "tag": "format"}); continue
        pg = eg.validate(pred[eid]["geometry"])
        base["pred_type"] = pg["type"]
        if gtype == "polygon":
            if pg["type"] != "polygon":   # a line answered on an area item
                t, d = ("ok" if e["iou"] >= 0.5 else "drew_line"), {"iou": e["iou"]}
            else:
                t, d = tag_area(eid, e, pg)
                assert abs(d["iou"] - e["iou"]) < 1e-6, (model, eid, d["iou"], e["iou"])
        else:
            t, d = tag_line(model, eid)
        rows.append({**base, **d, "tag": t})
    print(model, "done")

keys = sorted({k for r in rows for k in r}, key=lambda k: list(rows[0]).index(k) if k in rows[0] else 99)
with open(HERE / "item_tags.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(rows)
print("wrote", len(rows))
