#!/usr/bin/env python3
"""Score the Qwen3.5 size-scaling runs (9B, 2B) on the final 260 items with the main-table rules (2026-11-30).

No model calls. Run from benchmark/exports/eval_v2_20261119 with the hegrounding .venv python:
    ../../../.venv/bin/python qwen_size_scaling_20261130/code/score_size_scaling.py [--ref-27b PATH]

Main result (same as the main table, final260_main_20261129):
  raw replies -> unified lenient parsing (make_lenient_final260.py: strict parser first, then L1/L2/L3 only for
  replies that fail it) -> unchanged convert_predictions.py -> unchanged eval_geometry.py with gold/gold_polygon.jsonl
  and line_rules.csv. Metrics restricted to the 260 ids in pkg/ids.txt: mean IoU, hit@0.5, center-in
  (point_in_region; unscored rows count as miss), by difficulty level 1/2/3 (item_levels.csv of
  benchmark/diagnostics/difficulty_cue_20261126). Qwen-native replies (point_2d / bbox_2d) are NOT readable under the
  unified rule and score 0 there.
Diagnostic only (not in the main table): the replies that are still unreadable and hold "bbox_2d" (4 numbers) or
  "point_2d" (2 numbers) are read as a box / a point, under two readings: (a) native image pixels, (b) 0-1000 relative
  (the same scaling as every other answer). A point is scored as eval_geometry's point disc (radius 2% of diagonal).
  Every other row is identical to the main result.
--ref-27b: optional score_polygon.json of Qwen3.8-27B main run (final260_main_20261129/runs/qwen3.8-27b-4bit.score_polygon.json,
  on the MacBook) for a per-level side-by-side; without it only the reported headline IoU 0.200 is shown.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

W = Path("qwen_size_scaling_20261130")
MODELS = {"qwen3.5-9b-4bit": "Qwen3.5-9B 4bit", "qwen3.5-2b-4bit": "Qwen3.5-2B 4bit"}
LEVELS = Path("../../diagnostics/difficulty_cue_20261126/item_levels.csv")
OUT = W / "scores"

spec = importlib.util.spec_from_file_location("ml", W / "code/make_lenient_final260.py")
ml = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ml)


def latest_rows(path):
    latest = {}
    for l in open(path, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r["event_id"] not in latest or latest[r["event_id"]].get("error"):
                latest[r["event_id"]] = r
    return latest


def classify(raw):
    t = ml.clean(raw)
    found = sorted((t.find(k), k) for k in ("point_2d", "bbox_2d") if k in t)
    if found:  # whichever native key comes first
        return found[0][1] + ("" if ml.json_objects(t) else "_cutoff")
    objs = ml.json_objects(t)
    if any(str(o.get("type", "")).lower() == "none" for o in objs if isinstance(o, dict)):
        return "type_none"
    if any(str(o.get("type", "")).lower() == "point" or "point" in o for o in objs if isinstance(o, dict)):
        return "point_other"  # a single point under "type":"point" / "point" (not box/line, not point_2d)
    if not objs:
        return "no_json"
    return "other_json"


def native(raw):
    """First bbox_2d (4 numbers) or point_2d (2 numbers) in the reply, else None."""
    for o in ml.json_objects(ml.clean(raw)):
        if not isinstance(o, dict):
            continue
        b = o.get("bbox_2d")
        if isinstance(b, list) and len(b) == 4 and all(map(ml.is_num, b)):
            return "bbox_2d", [float(v) for v in b]
        p = o.get("point_2d")
        if isinstance(p, list) and len(p) == 2 and all(map(ml.is_num, p)):
            return "point_2d", [float(v) for v in p]
    return None


def native_geometry(kind, v, w, h, reading):
    sx, sy = (w / 1000.0, h / 1000.0) if reading == "k1000" else (1.0, 1.0)
    if kind == "point_2d":
        return {"type": "point", "coordinates": [[round(v[0] * sx, 2), round(v[1] * sy, 2)]]}
    x1, x2 = sorted((v[0], v[2]))
    y1, y2 = sorted((v[1], v[3]))
    if x1 == x2 or y1 == y2:
        return None
    c = [[x1 * sx, y1 * sy], [x2 * sx, y1 * sy], [x2 * sx, y2 * sy], [x1 * sx, y2 * sy]]
    return {"type": "polygon", "coordinates": [[round(x, 2), round(y, 2)] for x, y in c]}


def run_eval(pred_path, score_path):
    subprocess.run([sys.executable, str(W / "code/eval_geometry.py"), "--gold", "gold/gold_polygon.jsonl", "--pred", str(pred_path),
                    "--line-rules", "line_rules.csv", "--out", str(score_path)], check=True, stdout=subprocess.DEVNULL)
    return {e["event_id"]: e for e in json.load(open(score_path))["events"]}


def boot(vals, n=10000):
    a = np.asarray(vals, float)
    rng = np.random.default_rng(0)
    m = a[rng.integers(0, len(a), (n, len(a)))].mean(1)
    return [round(float(np.percentile(m, 2.5)), 4), round(float(np.percentile(m, 97.5)), 4)]


def metrics(ev, ids, level, ci=True):
    def block(sub):
        iou = [ev[e]["iou"] for e in sub]
        hit = [float(ev[e]["hit@0.5"]) for e in sub]
        cin = [float(bool(ev[e]["point_in_region"])) for e in sub]
        d = {"n": len(sub), "mean_iou": round(float(np.mean(iou)), 4), "hit@0.5": round(float(np.mean(hit)), 4),
             "center_in": round(float(np.mean(cin)), 4)}
        if ci:
            d.update(mean_iou_ci=boot(iou), hit_ci=boot(hit), center_in_ci=boot(cin))
        return d
    res = {"all": block(ids)}
    for l in (1, 2, 3):
        res[f"level{l}"] = block([e for e in ids if level[e] == l])
    for gt in ("polygon", "line"):
        res[gt] = block([e for e in ids if ev[e]["gold_type"] == gt])
    res["outcomes"] = {}
    for e in ids:
        o = ev[e]["outcome"]
        res["outcomes"][o] = res["outcomes"].get(o, 0) + 1
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref-27b", default=None)
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    ids = (W / "pkg/ids.txt").read_text().split()
    assert len(ids) == 260
    tasks = {t["event_id"]: t for t in map(json.loads, open(W / "pkg/tasks.jsonl", encoding="utf-8")) if t}
    level = {r["event_id"]: int(r["level"]) for r in csv.DictReader(open(LEVELS, encoding="utf-8"))}
    assert set(ids) <= set(level)
    results = {"ids": len(ids), "n_by_level": {l: sum(level[e] == l for e in ids) for l in (1, 2, 3)}, "models": {}}
    for m in MODELS:
        raw_path = W / f"runs/{m}.raw.jsonl"
        if not raw_path.exists():
            print("skip (no run):", m)
            continue
        latest = latest_rows(raw_path)
        missing = [e for e in ids if e not in latest or latest[e].get("error")]
        if missing:
            print(f"WARNING {m}: {len(missing)} items missing or errored; they score 0")
        out, rescued, still = [], [], []
        for e in ids:
            if e not in latest:
                continue
            r, t = latest[e], tasks[e]
            if r.get("error") or ml.strict_ok(r.get("raw"), t["width"], t["height"]):
                out.append(r)
                continue
            res = ml.lenient(r.get("raw"), t["width"], t["height"])
            if res:
                obj, note = res
                r = dict(r, raw_original=r["raw"], raw=json.dumps(obj), lenient_fix=note)
                rescued.append({"event_id": e, "rule": note, "original": r["raw_original"][:400], "read_as": obj})
            else:
                still.append({"event_id": e, "kind": classify(r.get("raw")), "original": (r.get("raw") or "")[:400]})
            out.append(r)
        lr = W / f"runs/{m}.lenient.raw.jsonl"
        lr.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
        pred = OUT / f"{m}.pred.json"
        subprocess.run([sys.executable, str(W / "code/convert_predictions.py"), "--raw", str(lr), "--tasks", str(W / "pkg/tasks.jsonl"),
                        "--out", str(pred)], check=True, stdout=subprocess.DEVNULL)
        ev = run_eval(pred, OUT / f"{m}.score_polygon.json")
        kinds = {}
        for s in still:
            kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
        rows = [latest[e] for e in ids if e in latest and not latest[e].get("error")]
        lat = [r["latency_s"] for r in rows]
        mr = {"main": metrics(ev, ids, level),
              "format": {"strict_ok": len(rows) - len(rescued) - len(still), "lenient_rescued": len(rescued),
                         "noncompliant": len(still), "noncompliant_by_kind": kinds, "missing_or_error": len(missing)},
              "latency_s": {"mean": round(float(np.mean(lat)), 2), "median": round(float(np.median(lat)), 2),
                            "max": round(float(np.max(lat)), 2), "total_h": round(float(np.sum(lat)) / 3600, 2)},
              "first_utc": min(r["time_utc"] for r in rows), "last_utc": max(r["time_utc"] for r in rows),
              "raw_sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
              "completion_tokens": {"mean": round(float(np.mean([r["usage"]["completion_tokens"] for r in rows])), 1),
                                    "max": max(r["usage"]["completion_tokens"] for r in rows)},
              "finish_reason": {}}
        for r in rows:
            mr["finish_reason"][r["finish_reason"]] = mr["finish_reason"].get(r["finish_reason"], 0) + 1
        # diagnostic readings of point_2d / bbox_2d
        preds_main = {p["event_id"]: p for p in json.load(open(pred))["predictions"]}
        mr["diagnostic"] = {}
        for reading in ("px", "k1000"):
            preds, n_conv = [], {"point_2d": 0, "bbox_2d": 0}
            for e in ids:
                p = dict(preds_main[e]) if e in preds_main else None
                if p and p.get("error") and e in latest and not latest[e].get("error"):
                    nat = native(latest[e]["raw"])
                    if nat:
                        g = native_geometry(nat[0], nat[1], tasks[e]["width"], tasks[e]["height"], reading)
                        if g:
                            p = {"event_id": e, "geometry": g, "diag_native": nat[0]}
                            n_conv[nat[0]] += 1
                if p:
                    preds.append(p)
            dp = OUT / f"{m}.diag_{reading}.pred.json"
            dp.write_text(json.dumps({"predictions": preds}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            dev = run_eval(dp, OUT / f"{m}.diag_{reading}.score_polygon.json")
            conv_ids = [p["event_id"] for p in preds if p.get("diag_native")]
            mr["diagnostic"][reading] = {"converted": n_conv, **metrics(dev, ids, level, ci=False),
                                         "converted_items_only": metrics(dev, conv_ids, level, ci=False)["all"] if conv_ids else None}
        results["models"][m] = mr
        (OUT / f"{m}.parse_log.json").write_text(json.dumps({"rescued": rescued, "noncompliant": still}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(m, json.dumps({"main_all": mr["main"]["all"], "format": mr["format"]}, ensure_ascii=False))
    if a.ref_27b:
        ev = {e["event_id"]: e for e in json.load(open(a.ref_27b))["events"]}
        results["ref_qwen3.8-27b"] = {"source": a.ref_27b, **metrics(ev, ids, level)}
    else:
        results["ref_qwen3.8-27b"] = {"source": "reported main table (final260_main_20261129), file not on Mac mini", "all": {"mean_iou": 0.200}}
    (OUT / "results_qwen_size_scaling_20261130.json").write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
