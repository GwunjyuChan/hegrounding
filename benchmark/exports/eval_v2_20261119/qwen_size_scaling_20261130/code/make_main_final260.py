#!/usr/bin/env python3
"""Official main-table runs for the final 260 items (2026-11-29, Lukaka's decision).

No model is re-run. Output: final260_main_20261129/runs/<model>.{raw.jsonl,pred.json,score_polygon.json} + MANIFEST.json.
  gemini-4-neon-low, gpt-6.2-sol, claude-opus-5-5: copied unchanged from final260_lenient_20261128/ (unified lenient parsing).
  qwen3.8-27b-4bit: the "no none option" version = rerun_nonone_20261128/runs/qwen3.8-27b-4bit-nonone260-lenient.raw.jsonl
      (185 items identical to the lenient main run; the 75 items that answered none re-run with prompt
      grounding-v2-nonone-20261128, which only drops the "{"type": "none"}" line). Same lenient parser.
  gemma-4-26b-q4: lenient rows of final260_lenient_20261128/, then x and y swapped in EVERY coordinate of EVERY reply
      that has a geometry (box [x1, y1, x2, y2] -> [y1, x1, y2, x2]; line point [x, y] -> [y, x]); {"type": "none"} unchanged.
      Reason: 11-25 probe (difficulty_cue_results_20261125.md) showed Gemma mostly answers y-first; swapping is a uniform
      post-hoc correction, not chosen per item. Each row keeps raw_original (and lenient_fix where present) and gets
      xy_swapped = true; raw becomes the swapped canonical JSON. Scored by the unchanged convert_predictions.py /
      eval_geometry.py.
Run from benchmark/exports/eval_v2_20261119:  python3 code/make_main_final260.py
"""
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

LEN = Path("final260_lenient_20261128")
NON = Path("rerun_nonone_20261128/runs/qwen3.8-27b-4bit-nonone260-lenient.raw.jsonl")
OUT = Path("final260_main_20261129")
ids = Path("runs/ids_260.txt").read_text().split()
ONLY = set(sys.argv[1:])  # optional: only (re)score these models; others must already exist

spec = importlib.util.spec_from_file_location("cp", "code/convert_predictions.py")
cp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)


def rows(p):
    r = {json.loads(l)["event_id"]: json.loads(l) for l in open(p, encoding="utf-8") if l.strip()}
    assert set(r) == set(ids), p
    return r


def swap(r):
    try:
        o = cp.extract_json(r.get("raw"))
    except ValueError:
        return r  # unparseable: stays 0
    k = str(o.get("type", "")).lower()
    if k == "box":
        x1, y1, x2, y2 = o["bbox"]
        new = {"type": "box", "bbox": [y1, x1, y2, x2]}
    elif k == "line":
        new = {"type": "line", "points": [[p[1], p[0]] for p in o["points"]]}
    else:
        return r  # none
    return dict(r, raw_original=r.get("raw_original", r["raw"]), raw=json.dumps(new), xy_swapped=True)


def write(model, data):
    if ONLY and model not in ONLY:
        p = OUT / f"runs/{model}.raw.jsonl"
        return hashlib.sha256(p.read_bytes()).hexdigest()
    p = OUT / f"runs/{model}.raw.jsonl"
    p.write_text("".join(json.dumps(data[e], ensure_ascii=False) + "\n" for e in ids), encoding="utf-8")
    subprocess.run([sys.executable, "code/convert_predictions.py", "--raw", str(p), "--tasks", str(OUT / "tasks.jsonl"),
                    "--out", str(OUT / f"runs/{model}.pred.json")], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, "code/eval_geometry.py", "--gold", "gold/gold_polygon.jsonl", "--pred", str(OUT / f"runs/{model}.pred.json"),
                    "--line-rules", "line_rules.csv", "--out", str(OUT / f"runs/{model}.score_polygon.json")], check=True, stdout=subprocess.DEVNULL)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    (OUT / "runs").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(LEN / "tasks.jsonl", OUT / "tasks.jsonl")
    man = {}
    for m in ["gemini-4-neon-low", "gpt-6.2-sol", "claude-opus-5-5"]:
        man[m] = {"source": str(LEN / f"runs/{m}.raw.jsonl"), "sha256": write(m, rows(LEN / f"runs/{m}.raw.jsonl"))}
    q = rows(NON)
    man["qwen3.8-27b-4bit"] = {"source": str(NON), "note": "no-none prompt for the 75 items that answered none in the main run",
                               "sha256": write("qwen3.8-27b-4bit", q)}
    g = {e: swap(r) for e, r in rows(LEN / "runs/gemma-4-26b-q4.raw.jsonl").items()}
    man["gemma-4-26b-q4"] = {"source": str(LEN / "runs/gemma-4-26b-q4.raw.jsonl"), "note": "lenient + x/y swapped in every geometry",
                             "n_swapped": sum(1 for r in g.values() if r.get("xy_swapped")), "sha256": write("gemma-4-26b-q4", g)}
    (OUT / "MANIFEST.json").write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(man, indent=1))


if __name__ == "__main__":
    main()
