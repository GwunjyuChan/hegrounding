#!/usr/bin/env python3
"""Unified lenient parsing for the final 260 items, all models (2026-11-28, Lukaka "方案一").

No model is re-run. Input: final260_20261126/runs/<model>.raw.jsonl (the same replies the 11-26 report scored).
Output: final260_lenient_20261128/runs/<model>.{raw.jsonl,pred.json,score_polygon.json} + rescue_log.json.

Rule (same for every model): a reply is scored whenever its shape (box / line) and its coordinates can be read.
  Step 0  The 11-26 parser (code/convert_predictions.py) already: drops <think>...</think>, drops ``` fences, and takes
          the first complete JSON object anywhere in the text, so prose before/after the JSON was already accepted.
          A reply that parses there is left exactly as it is (no change for any model).
  Step 1  Only replies that failed there are retried with the lenient reader:
    L1 missing / unknown "type": shape taken from the coordinate key:
         "bbox" or "box" holding 4 numbers (or 2 [x, y] corners) -> box;
         "points" or "line" holding >= 2 [x, y] points (or a flat even list of >= 4 numbers) -> line.
    L2 known "type" but coordinates in another layout: a line given as a flat list [x1, y1, x2, y2, ...] is paired up;
         a box given as [[x1, y1], [x2, y2]] is flattened.
    L3 no complete JSON object (reply cut off): if a "type" of box/line is readable, keep the box's 4 numbers, or every
         complete [x, y] pair of the line written before the cut (>= 2 needed).
  Still 0: {"type": "none"} (an explicit abstention, it states no shape), a degenerate box (zero width or height),
  replies with no readable shape or coordinates.
A rescued row keeps the reply as "raw_original", gets "lenient_fix" (rule + note) and a canonical "raw" JSON, so the
unchanged convert_predictions.py / eval_geometry.py score it exactly like any other reply.

Run from the package folder benchmark/exports/eval_v2_20261119:
    python3 code/make_lenient_final260.py
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SRC = Path("final260_20261126")
OUT = Path("final260_lenient_20261128")
MODELS = ["gemini-4-neon-low", "gpt-6.2-sol", "claude-opus-5-5", "qwen3.8-27b-4bit", "gemma-4-26b-q4"]

spec = importlib.util.spec_from_file_location("cp", "code/convert_predictions.py")
cp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)

NUM = r"-?\d+(?:\.\d+)?"


def clean(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    return re.sub(r"```(?:json)?", "", text)


def json_objects(text):
    """Every complete, parseable JSON object in the text, in order."""
    out, start = [], text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            if depth == 0:
                try:
                    out.append(json.loads(text[start:i + 1]))
                except json.JSONDecodeError:
                    pass
                break
        start = text.find("{", start + 1)
    return out


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def as_points(v):
    """List of [x, y] from [[x, y], ...] or a flat even list [x1, y1, x2, y2, ...]; None otherwise."""
    if not isinstance(v, list) or not v:
        return None, None
    if all(isinstance(p, (list, tuple)) and len(p) == 2 and all(map(is_num, p)) for p in v):
        return [list(p) for p in v], "pairs"
    if all(map(is_num, v)) and len(v) >= 4 and len(v) % 2 == 0:
        return [[v[i], v[i + 1]] for i in range(0, len(v), 2)], "flat"
    return None, None


def as_box(v):
    if isinstance(v, list) and len(v) == 4 and all(map(is_num, v)):
        return list(v), "flat4"
    pts, how = as_points(v)
    if pts and len(pts) == 2 and how == "pairs":
        return pts[0] + pts[1], "2corners"
    return None, None


def from_object(o):
    if not isinstance(o, dict):
        return None
    kind = str(o.get("type", "")).lower().strip()
    if kind == "none":
        return None
    if kind == "box":
        for k in ("bbox", "box"):
            b, how = as_box(o.get(k))
            if b:
                return {"type": "box", "bbox": b}, f"L2 box coordinates as {how} under '{k}'"
    if kind == "line":
        for k in ("points", "line"):
            p, how = as_points(o.get(k))
            if p and len(p) >= 2:
                return {"type": "line", "points": p}, f"L2 line points as {how} list under '{k}'"
    # L1: shape from the coordinate key
    for k in ("bbox", "box"):
        b, how = as_box(o.get(k))
        if b:
            return {"type": "box", "bbox": b}, f"L1 no type, '{k}' with {how} -> box" + (f" (type was {kind!r})" if kind else "")
    for k in ("points", "line"):
        p, how = as_points(o.get(k))
        if p and len(p) >= 2:
            return {"type": "line", "points": p}, f"L1 no type, '{k}' with {how} points -> line" + (f" (type was {kind!r})" if kind else "")
    return None


def from_truncated(text):
    m = re.search(r'"type"\s*:\s*"(box|line)"', text)
    if not m:
        return None
    if m.group(1) == "box":
        b = re.search(r'"(?:bbox|box)"\s*:\s*\[\s*(%s)\s*,\s*(%s)\s*,\s*(%s)\s*,\s*(%s)\s*\]' % (NUM, NUM, NUM, NUM), text)
        if b:
            return {"type": "box", "bbox": [float(x) for x in b.groups()]}, "L3 cut-off reply, box coordinates complete"
        return None
    k = re.search(r'"(?:points|line)"\s*:\s*\[', text)
    if not k:
        return None
    pts = [[float(a), float(b)] for a, b in re.findall(r"\[\s*(%s)\s*,\s*(%s)\s*\]" % (NUM, NUM), text[k.end():])]
    if len(pts) >= 2:
        return {"type": "line", "points": pts}, f"L3 cut-off reply, kept the {len(pts)} complete points before the cut"
    return None


def lenient(raw, w, h):
    text = clean(raw)
    for o in json_objects(text):
        r = from_object(o)
        if r:
            obj, note = r
            try:
                cp.to_geometry(obj, w, h)
                return obj, note
            except (ValueError, KeyError, TypeError):
                continue
    if not json_objects(text):
        r = from_truncated(text)
        if r:
            try:
                cp.to_geometry(r[0], w, h)
                return r
            except (ValueError, KeyError, TypeError):
                pass
    return None


def strict_ok(raw, w, h):
    try:
        cp.to_geometry(cp.extract_json(raw), w, h)
        return True
    except (ValueError, KeyError, TypeError):
        return False


def main():
    (OUT / "runs").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC / "tasks.jsonl", OUT / "tasks.jsonl")
    tasks = {t["event_id"]: t for t in map(json.loads, open(OUT / "tasks.jsonl", encoding="utf-8")) if t}
    log = {}
    for m in MODELS:
        rows = [json.loads(l) for l in open(SRC / f"runs/{m}.raw.jsonl", encoding="utf-8") if l.strip()]
        assert len(rows) == 260 and len({r["event_id"] for r in rows}) == 260, m
        out, rescued, still = [], [], []
        for r in rows:
            t = tasks[r["event_id"]]
            if r.get("error") or strict_ok(r.get("raw"), t["width"], t["height"]):
                out.append(r)
                continue
            res = lenient(r.get("raw"), t["width"], t["height"])
            if res:
                obj, note = res
                r = dict(r, raw_original=r["raw"], raw=json.dumps(obj), lenient_fix=note)
                rescued.append({"event_id": r["event_id"], "rule": note, "original": r["raw_original"][:400],
                                "read_as": obj if len(json.dumps(obj)) < 400 else {"type": obj["type"], "n_points": len(obj.get("points", []))}})
            else:
                still.append({"event_id": r["event_id"], "original": (r.get("raw") or "")[:400]})
            out.append(r)
        p = OUT / f"runs/{m}.raw.jsonl"
        p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
        subprocess.run([sys.executable, "code/convert_predictions.py", "--raw", str(p), "--tasks", str(OUT / "tasks.jsonl"),
                        "--out", str(OUT / f"runs/{m}.pred.json")], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([sys.executable, "code/eval_geometry.py", "--gold", "gold/gold_polygon.jsonl",
                        "--pred", str(OUT / f"runs/{m}.pred.json"), "--line-rules", "line_rules.csv",
                        "--out", str(OUT / f"runs/{m}.score_polygon.json")], check=True, stdout=subprocess.DEVNULL)
        log[m] = {"rescued": len(rescued), "still_unparseable": len(still), "rescued_items": rescued, "still_items": still}
        print(m, "rescued", len(rescued), "still unparseable", len(still))
    (OUT / "rescue_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
