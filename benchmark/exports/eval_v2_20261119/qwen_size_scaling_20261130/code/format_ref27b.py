#!/usr/bin/env python3
"""Format compliance of the Qwen3.8-27B no-none main run under the same strict -> lenient rule as score_size_scaling.py (2026-12-02).
Reads final260_main_20261129/runs/qwen3.8-27b-4bit.raw.jsonl (raw_original where lenient rescued). No model calls.
Run from benchmark/exports/eval_v2_20261119: ../../../.venv/bin/python qwen_size_scaling_20261130/code/format_ref27b.py
"""
import json, importlib.util, sys
from pathlib import Path
W=Path("qwen_size_scaling_20261130")
sys.argv=["x"]
spec=importlib.util.spec_from_file_location("s", W/"code/score_size_scaling.py"); s=importlib.util.module_from_spec(spec); spec.loader.exec_module(s)
ml=s.ml
ids=(W/"pkg/ids.txt").read_text().split()
tasks={t["event_id"]:t for t in map(json.loads,open(W/"pkg/tasks.jsonl"))}
rows={}
for l in open("final260_main_20261129/runs/qwen3.8-27b-4bit.raw.jsonl"):
    if l.strip(): r=json.loads(l); rows[r["event_id"]]=r
print(len(rows), sum(1 for r in rows.values() if "raw_original" in r), sum(1 for r in rows.values() if r.get("lenient_fix")))
strict=resc=still=0; kinds={}; notes={}
for e in ids:
    r=rows[e]; raw=r.get("raw_original", r.get("raw")); t=tasks[e]
    if r.get("error") or ml.strict_ok(raw,t["width"],t["height"]): strict+=1; continue
    res=ml.lenient(raw,t["width"],t["height"])
    if res: resc+=1; notes[res[1]]=notes.get(res[1],0)+1
    else:
        still+=1; k=s.classify(raw); kinds[k]=kinds.get(k,0)+1; print("NC",e,raw[:200])
print(dict(strict=strict,rescued=resc,notes=notes,noncompliant=still,kinds=kinds))
