#!/usr/bin/env python3
"""Summary table for the OCR baseline report (2026-12-03): all metrics from the score files, plus gold box / polygon
split (a gold polygon with 4 axis-aligned corners counts as a box). Run from benchmark/exports/eval_v2_20261119."""
import csv, json
import numpy as np
from pathlib import Path
O = Path("ocr_baseline_20261203")
ids = Path("qwen_size_scaling_20261130/pkg/ids.txt").read_text().split()
level = {r["event_id"]: int(r["level"]) for r in csv.DictReader(open("../../diagnostics/difficulty_cue_20261126/item_levels.csv"))}
gold = {json.loads(l)["event_id"]: json.loads(l)["geometry"] for l in open("gold/gold_polygon.jsonl")}
def shape(g):
    if g["type"] == "line": return "line"
    c = g["coordinates"]
    if len(c) == 4 and len({round(p[0], 2) for p in c}) == 2 and len({round(p[1], 2) for p in c}) == 2: return "box"
    return "polygon"
kind = {e: shape(gold[e]) for e in ids}
files = {"OCR baseline (no match = 0)": O / "scores/ocr-baseline.score_polygon.json",
         "OCR baseline (no match = centre box)": O / "scores/ocr-baseline-centre.score_polygon.json",
         "OCR oracle (diagnostic, uses gold)": O / "scores/ocr-oracle.score_polygon.json"}
for m, n in [("gemini-4-neon-low", "Gemini 4 Neon"), ("gpt-6.2-sol", "gpt-6.2-sol"), ("claude-opus-5-5", "Claude Opus 5.5"),
             ("qwen3.8-27b-4bit", "Qwen3.8-27B"), ("gemma-4-26b-q4", "Gemma 4 26B")]:
    files[n] = Path(f"final260_main_20261129/runs/{m}.score_polygon.json")
out = {"n_kind": {k: sum(v == k for v in kind.values()) for k in ("box", "polygon", "line")}, "rows": {}}
for name, f in files.items():
    ev = {x["event_id"]: x for x in json.load(open(f))["events"]}
    def b(sub):
        return [round(float(np.mean([ev[e]["iou"] for e in sub])), 3), round(float(np.mean([float(ev[e]["hit@0.5"]) for e in sub])), 3),
                round(float(np.mean([float(bool(ev[e]["point_in_region"])) for e in sub])), 3)]
    r = {"all": b(ids)}
    for l in (1, 2, 3): r[f"L{l}"] = b([e for e in ids if level[e] == l])
    for k in ("box", "polygon", "line"): r[k] = b([e for e in ids if kind[e] == k])
    out["rows"][name] = r
(O / "scores/summary_table.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
print(out["n_kind"])
print("| model | IoU | hit@0.5 | centre-in | IoU L1/L2/L3 | IoU box/polygon/line |")
for n, r in out["rows"].items():
    print(f"| {n} | {r['all'][0]:.3f} | {r['all'][1]:.3f} | {r['all'][2]:.3f} | {r['L1'][0]:.3f} / {r['L2'][0]:.3f} / {r['L3'][0]:.3f} | {r['box'][0]:.3f} / {r['polygon'][0]:.3f} / {r['line'][0]:.3f} |")
print("centre-in L1/L2/L3:"); [print(n, r['L1'][2], r['L2'][2], r['L3'][2], 'hit', r['L1'][1], r['L2'][1], r['L3'][1]) for n, r in out["rows"].items()]
