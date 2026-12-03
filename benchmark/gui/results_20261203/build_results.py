#!/usr/bin/env python3
"""Build the static eval results page, 2026-12-03 version: the 11-30 page (official 11-29 main table + language ablation),
unchanged, plus three supplementary rows that are NOT part of the main table:
  OCR        = OCR baseline (no VLM): Apple Vision OCR + deterministic name matching (ocr_baseline_20261203)
  Qwen3.5-9B / Qwen3.5-2B = model-size comparison (qwen_size_scaling_20261130; Qwen3.5, one generation before Qwen3.8)
They appear in the summary table, grouped charts and per-item map view like the other models.

No model calls. Run from the repo root:  .venv/bin/python benchmark/gui/results_20261203/build_results.py
Inputs
  benchmark/gui/results_20261130/dist/results_20261130.json            live 11-30 page data, copied as is (asserted sha256)
  benchmark/diagnostics/results_page_20261203/{item_metrics.csv,results.json,runs/}   the three supplementary runs,
      computed by results_page_20261203/compute.py (a copy of main_final260_20261129/compute.py, same metrics)
  benchmark/exports/eval_v2_20261119/ocr_baseline_20261203/scores/results_ocr_baseline_20261203.json  (OCR upper bound note)
Output: benchmark/gui/results_20261203/dist/{results.html,results_20261203.json}
"""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT = HERE / "dist"
DATA_NAME = "results_20261203.json"
PREV = ROOT / "benchmark/gui/results_20261130/dist/results_20261130.json"
PREV_SHA = "af78d11a36705ed3c19b09ac5c3d576483f61361f72496dc902196b18e4697ae"
SUP = ROOT / "benchmark/diagnostics/results_page_20261203"
OCRRES = ROOT / "benchmark/exports/eval_v2_20261119/ocr_baseline_20261203/scores/results_ocr_baseline_20261203.json"
NEW = [("qwen3.5-9b-4bit", "Qwen3.5-9B"), ("qwen3.5-2b-4bit", "Qwen3.5-2B"), ("ocr-baseline", "OCR")]
N_BOOT, SEED = 10000, 0
rng = np.random.default_rng(SEED)
assert hashlib.sha256(PREV.read_bytes()).hexdigest() == PREV_SHA, "11-30 page data changed"
data = json.loads(PREV.read_text(encoding="utf-8"))
MAIN5 = list(data["models"])


def fnum(v):
    if v in ("", "None", None):
        return None
    if v in ("True", "False"):
        return v == "True"
    try:
        return float(v)
    except ValueError:
        return v


def boot_mean(v):
    v = np.asarray(v, dtype=float)
    if len(v) < 2:
        return None
    s = np.sort(v[rng.integers(0, len(v), size=(N_BOOT, len(v)))].mean(1))
    return [round(float(s[int(0.025 * N_BOOT)]), 4), round(float(s[int(0.975 * N_BOOT) - 1]), 4)]


def r4(x):
    return None if x is None else round(float(x), 4)


items = {(r["event_id"], r["model"]): {k: fnum(v) for k, v in r.items()}
         for r in csv.DictReader(open(SUP / "item_metrics.csv", encoding="utf-8"))}
ca = json.load(open(SUP / "results.json", encoding="utf-8"))
score = {s: {e["event_id"]: e for e in json.load(open(SUP / f"runs/{m}.score_polygon.json"))["events"]} for m, s in NEW}
preds = {s: {p["event_id"]: p for p in json.load(open(SUP / f"runs/{m}.pred.json"))["predictions"]} for m, s in NEW}
ids = [e["id"] for e in data["events"]]

# per-event model entries (same fields as the 11-29 build)
for ev in data["events"]:
    eid = ev["id"]
    for _, short in NEW:
        it, sc, p = items[(eid, short)], score[short][eid], preds[short].get(eid, {})
        assert abs(it["iou"] - sc["iou"]) < 1e-3, (eid, short)
        ev["models"][short] = {
            "status": it["pred_status"], "geom": p.get("geometry"), "raw": (p.get("raw") or "")[:600],
            "iou": r4(sc["iou"]), "biou": r4(sc.get("boundary_iou")), "outcome": sc["outcome"],
            "center": [r4(it["pred_cx"]), r4(it["pred_cy"])] if it["has_pred"] else None,
            "dist_pct": r4(it["dist_pct"]), "dist_m": r4(it["dist_m"]), "hit5": bool(it["hit5"]),
            "recall": r4(it["recall"]), "precision": r4(it["precision"]), "area_ratio": r4(it["area_ratio"])}

# summary rows
for _, short in NEW:
    es = [score[short][e] for e in ids]
    poly = [e for e in es if e["gold_type"] == "polygon"]
    g = ca["groups"][short]["全部:全部"]
    data["summary"][short] = {
        "n": len(es), "mean_iou": r4(np.mean([e["iou"] for e in es])), "mean_iou_ci": boot_mean([e["iou"] for e in es]),
        "hit50": round(float(np.mean([e["hit@0.5"] for e in es])), 6),  # 6 decimals: 3/260 must show as 1.2%, not 1.1% "hit50_ci": boot_mean([float(e["hit@0.5"]) for e in es]),
        "biou": r4(np.mean([e.get("boundary_iou", 0.0) for e in poly])), "n_poly": len(poly),
        "dist_pct_median": r4(g["全部题型"]["dist_pct"]["median"]), "dist_pct_ci": g["全部题型"]["dist_pct"]["median_ci"],
        "dist_m_median": r4(g["全部题型"]["dist_m"]["median"]), "dist_m_ci": g["全部题型"]["dist_m"]["median_ci"],
        "n_dist_m": g["全部题型"]["n_dist_m"],
        "hit5": r4(g["全部题型"]["hit5"]["rate"]), "hit5_ci": g["全部题型"]["hit5"]["ci"],
        "poly_recall": r4(g["面状"]["recall"]["mean"]), "poly_recall_ci": g["面状"]["recall"]["ci"],
        "poly_precision": r4(g["面状"]["precision"]["mean"]), "poly_precision_ci": g["面状"]["precision"]["ci"],
        "line_recall": r4(g["线状"]["recall"]["mean"]), "line_recall_ci": g["线状"]["recall"]["ci"],
        "line_precision": r4(g["线状"]["precision"]["mean"]), "line_precision_ci": g["线状"]["precision"]["ci"],
        "no_pred": g["全部题型"]["n_no_pred"],
        "n_none": sum(e["outcome"] == "false_abstention" for e in es),
        "n_invalid": sum(e["outcome"] == "invalid_prediction" for e in es)}

# grouped metrics (same groupings as the 11-29 build)
GROUPINGS = {"难度": lambda e: f"第{e['level']}档", "类别": lambda e: e["category4"], "尺度": lambda e: e["scale"], "形状": lambda e: e["shape"]}
SUBTYPES = {"全部题型": lambda e: True, "面状": lambda e: e["gold_type"] == "polygon", "线状": lambda e: e["gold_type"] == "line"}
for gname, key in GROUPINGS.items():
    order = data["groups"][gname]["order"]
    for _, short in NEW:
        for val in order:
            for st, sf in SUBTYPES.items():
                sub = [e for e in data["events"] if key(e) == val and sf(e)]
                if not sub:
                    continue
                c = ca["groups"][short][f"{gname}:{val}"][st]
                ious = [e["models"][short]["iou"] for e in sub]
                hits = [float(score[short][e["id"]]["hit@0.5"]) for e in sub]
                data["groups"][gname]["data"][f"{short}|{val}|{st}"] = {
                    "n": len(sub), "no_pred": c["n_no_pred"],
                    "iou": [r4(np.mean(ious)), boot_mean(ious)], "hit50": [r4(np.mean(hits)), boot_mean(hits)],
                    "dist_pct": [r4(c["dist_pct"]["median"]), c["dist_pct"]["median_ci"]],
                    "hit5": [r4(c["hit5"]["rate"]), c["hit5"]["ci"]],
                    "recall": [r4(c["recall"]["mean"]), c["recall"]["ci"]],
                    "precision": [r4(c["precision"]["mean"]), c["precision"]["ci"]],
                    "area_ratio": [r4(c["area_ratio"]["median"]), c["area_ratio"]["median_ci"]]}

for m, short in NEW:
    data["models"].append(short)
    data["model_ids"][short] = m
    data["level_tests"][short] = ca["level_tests"][short]
ocr = json.load(open(OCRRES, encoding="utf-8"))
data["main_models"] = MAIN5
data["supplementary"] = {"models": [s for _, s in NEW],
                         "ocr_oracle": {k: r4(ocr["diagnostic_ocr_oracle"]["all"][k]) for k in ("mean_iou", "hit@0.5", "center_in")},
                         "ocr_matched": ocr["matched"]}
data["built"] = "2026-12-03"
OUT.mkdir(exist_ok=True)
(OUT / DATA_NAME).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
(OUT / "results.html").write_text((HERE / "template.html").read_text(encoding="utf-8").replace("__DATA_URL__", DATA_NAME), encoding="utf-8")
for _, s in NEW:
    print(s, data["summary"][s]["mean_iou"], data["summary"][s]["hit50"])
for f in ("results.html", DATA_NAME):
    print(f, hashlib.sha256((OUT / f).read_bytes()).hexdigest())
