#!/usr/bin/env python3
"""Turn raw model replies into the prediction file read by eval_geometry.py.

Model coordinates are 0-1000 relative to the image; they are converted to native
image pixels. A box becomes a 4-corner polygon, a line stays a line, "none"
becomes geometry null (abstention). Unparseable replies keep an "error" field and
score 0. Out-of-image coordinates are kept as given, not clipped.

Usage (from the package folder):
    python3 code/convert_predictions.py --raw runs/gpt-5.raw.jsonl --out runs/gpt-5.pred.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def extract_json(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    break
        start = text.find("{", start + 1)
    raise ValueError("no JSON object in reply")


def to_geometry(obj, width, height):
    sx, sy = width / 1000.0, height / 1000.0
    kind = str(obj.get("type", "")).lower()
    if kind == "none":
        return None
    if kind == "box":
        x1, y1, x2, y2 = (float(v) for v in obj["bbox"])
        x1, x2 = sorted((x1, x2))
        y1, y2 = sorted((y1, y2))
        if x1 == x2 or y1 == y2:
            raise ValueError("degenerate box")
        c = [[x1 * sx, y1 * sy], [x2 * sx, y1 * sy], [x2 * sx, y2 * sy], [x1 * sx, y2 * sy]]
        return {"type": "polygon", "coordinates": [[round(x, 2), round(y, 2)] for x, y in c]}
    if kind == "line":
        pts = [[round(float(x) * sx, 2), round(float(y) * sy, 2)] for x, y in obj["points"]]
        if len(pts) < 2:
            raise ValueError("line needs at least 2 points")
        return {"type": "line", "coordinates": pts}
    raise ValueError(f"unknown answer type {kind!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw", required=True)
    ap.add_argument("--tasks", default="tasks.jsonl")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    tasks = {t["event_id"]: t for t in map(json.loads, Path(a.tasks).read_text(encoding="utf-8").splitlines()) if t}
    latest = {}
    for l in Path(a.raw).read_text(encoding="utf-8").splitlines():
        if l.strip():
            r = json.loads(l)
            if r["event_id"] not in latest or latest[r["event_id"]].get("error"):
                latest[r["event_id"]] = r
    preds, counts = [], {}
    for eid, r in sorted(latest.items()):
        t = tasks[eid]
        p = {"event_id": eid, "model": r.get("model"), "raw": r.get("raw")}
        try:
            if r.get("error"):
                raise ValueError("api error: " + r["error"])
            p["geometry"] = to_geometry(extract_json(r["raw"]), t["width"], t["height"])
            kind = p["geometry"]["type"] if p["geometry"] else "none"
        except (ValueError, KeyError, TypeError) as e:
            p["geometry"], p["error"], kind = None, str(e), "error"
        counts[kind] = counts.get(kind, 0) + 1
        preds.append(p)
    Path(a.out).write_text(json.dumps({"predictions": preds}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    missing = sorted(set(tasks) - set(latest))
    print(json.dumps({"converted": len(preds), "by_type": counts, "missing": len(missing)}))


if __name__ == "__main__":
    main()
