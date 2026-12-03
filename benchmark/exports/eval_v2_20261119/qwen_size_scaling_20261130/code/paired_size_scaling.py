#!/usr/bin/env python3
"""Paired IoU differences for the Qwen size-scaling comparison on the final 260 items (2026-12-02).

Same method as the main table (benchmark/diagnostics/main_final260_20261129/paired_iou.py): per-item IoU difference,
sign-flip permutation test (two-sided, 10 000 draws) and bootstrap 95% CI (2 000 resamples) of the mean difference,
random.Random(0). Main pairs first (27B - 9B, 9B - 2B, 27B - 2B), then one diagnostic pair with 9B's native
point_2d / bbox_2d read as 0-1000 relative coordinates (not in the main table).

27B = Qwen3.8-27B 4bit no-none main run (final260_main_20261129/runs/qwen3.8-27b-4bit.score_polygon.json, MacBook);
9B / 2B = Qwen3.5 runs scored by score_size_scaling.py. Run from benchmark/exports/eval_v2_20261119:
    ../../../.venv/bin/python qwen_size_scaling_20261130/code/paired_size_scaling.py
"""
import json
import random
from pathlib import Path

W = Path("qwen_size_scaling_20261130")
ids = sorted((W / "pkg/ids.txt").read_text().split())
assert len(ids) == 260 and ids == sorted(Path("runs/ids_260.txt").read_text().split())


def iou(path):
    ev = {e["event_id"]: e["iou"] for e in json.load(open(path))["events"]}
    assert set(ids) <= set(ev), path
    return ev


Q27 = iou("final260_main_20261129/runs/qwen3.8-27b-4bit.score_polygon.json")
Q9 = iou(W / "scores/qwen3.5-9b-4bit.score_polygon.json")
Q2 = iou(W / "scores/qwen3.5-2b-4bit.score_polygon.json")
Q9k = iou(W / "scores/qwen3.5-9b-4bit.diag_k1000.score_polygon.json")
rng = random.Random(0)


def paired(a, b):
    d = [a[e] - b[e] for e in ids]
    obs = sum(d) / len(d)
    ge = sum(abs(sum(x if rng.random() < .5 else -x for x in d) / len(d)) >= abs(obs) - 1e-12 for _ in range(10000))
    bs = sorted(sum(rng.choice(d) for _ in d) / len(d) for _ in range(2000))
    return {"mean_diff": round(obs, 4), "ci95": [round(bs[50], 4), round(bs[1949], 4)], "p_perm": round((ge + 1) / 10001, 4),
            "a_better": sum(x > 0 for x in d), "b_better": sum(x < 0 for x in d), "tie": sum(x == 0 for x in d)}


out = {"27B - 9B": paired(Q27, Q9), "9B - 2B": paired(Q9, Q2), "27B - 2B": paired(Q27, Q2),
       "27B - 9B(diag k1000)": paired(Q27, Q9k)}
print(json.dumps(out, ensure_ascii=False, indent=1))
(W / "scores/paired_iou_size_scaling.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
