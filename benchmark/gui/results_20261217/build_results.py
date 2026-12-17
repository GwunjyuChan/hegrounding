#!/usr/bin/env python3
"""Build the 2026-12-17 results page: organised as conclusion -> evidence.

Same data as the 12-11 page (no model calls, no new scores). Adds:
  - by-type paired tests the size conclusion needs (Qwen3.5-27B - 9B, 9B - 2B) and the Gemma
    active-parameter check (Qwen4-35B-A3B - Gemma, Qwen3.5-35B-A3B - Gemma), computed from the per-item
    metrics already in results_20261211.json with the same method as by_type_20261209/compute.py
    (bootstrap 95% CI of the mean difference + sign-flip permutation, 10 000 each; Wilcoxon on distances)
  - numbers from other reports, copied with their source file (patch experiment, Gemini default thinking,
    Gemma prompt length, Qwen3.5-27B thinking cost, Qwen3.5-9B format correction, none-option ablation)

Run from the repo root (needs numpy + scipy):  python3 benchmark/gui/results_20261217/build_results.py
Input:  benchmark/gui/results_20261211/dist/results_20261211.json
Output: benchmark/gui/results_20261217/dist/{results.html,results_20261217.json}
"""
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT = HERE / "dist"
DATA_NAME = "results_20261217.json"
PREV = ROOT / "benchmark/gui/results_20261211/dist/results_20261211.json"
SEED, N_BOOT = 20261217, 10000
rng = np.random.default_rng(SEED)

D = json.loads(PREV.read_text(encoding="utf-8"))
ev = D["events"]


def boot_mean(d):
    s = d[rng.integers(0, len(d), size=(N_BOOT, len(d)))].mean(1)
    return [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))]


def paired(a, b):
    out = {}
    for typ, key in (("polygon", "iou"), ("line", "f1")):
        x = np.array([float(e["models"][a][key] or 0) for e in ev if e["gold_type"] == typ])
        y = np.array([float(e["models"][b][key] or 0) for e in ev if e["gold_type"] == typ])
        d = x - y
        flips = rng.choice([-1, 1], size=(N_BOOT, len(d)))
        p = (np.sum(np.abs((flips * d).mean(1)) >= abs(d.mean()) - 1e-12) + 1) / (N_BOOT + 1)
        out["area_iou" if typ == "polygon" else "line_F1"] = {"n": len(d), "diff": float(d.mean()), "ci": boot_mean(d), "p_perm": float(p)}
    big = 1e3
    x = np.array([big if e["models"][a]["mean_dist"] is None else e["models"][a]["mean_dist"] for e in ev if e["gold_type"] == "line"])
    y = np.array([big if e["models"][b]["mean_dist"] is None else e["models"][b]["mean_dist"] for e in ev if e["gold_type"] == "line"])
    out["line_mean_dist"] = {"median_diff": float(np.median(x - y)), "p_wilcoxon": float(wilcoxon(x, y).pvalue)}
    return out


# sanity check: our recomputation reproduces a published difference exactly (point estimate)
chk = paired("Qwen4-35B-A3B", "Qwen3.5-27B")
ref = D["paired"]["Qwen4-35B-A3B − Qwen3.5-27B"]
assert abs(chk["area_iou"]["diff"] - ref["area_iou"]["diff"]) < 1e-3, (chk, ref)
assert abs(chk["line_F1"]["diff"] - ref["line_F1"]["diff"]) < 1e-3, (chk, ref)

extra_pairs = {f"{a} − {b}": paired(a, b) for a, b in [
    ("Qwen3.5-27B", "Qwen3.5-9B"), ("Qwen3.5-9B", "Qwen3.5-2B"),
    ("Qwen4-35B-A3B", "Gemma"), ("Qwen3.5-35B-A3B", "Gemma")]}

# numbers taken from reports (not recomputed here); each with its source
evidence = {
    "size_9b_format": {"src": "docs/design/qwen_size_scaling_results_20261130.md",
                       "note": "Qwen3.5-9B: 99/260 replies in Qwen's native bbox_2d / point_2d format (unreadable by the unified rule, scored 0). Converted, 260-item mixed IoU 0.086 vs 27B (Qwen3.8) 0.200; paired +0.114 [0.087, 0.142], p < 0.001."},
    "thinking_cost": {"src": "docs/design/qwen35_27b_thinking_results_20261204.md",
                      "sec_think": 316, "sec_nothink": 78, "capped": 169, "budget": 4096},
    "gemini_default99": {"src": "docs/design/model_run_settings_20261119.md (runs/gemini-4-neon-default-partial99.raw.jsonl)",
                         "n": 99, "iou_default": 0.437, "iou_low": 0.430, "hit_default": 0.444,
                         "note": "first 99 items in id order (67 Napoleon), not a random subset; 260-item mixed IoU; prompt grounding-v2-20261119 before the 37-question fix; no test"},
    "gemma_context": {"src": "final260_main_20261208/runs/gemma-4-26b-q4.raw.jsonl usage; patch_c2f_results_20261211.md (Mac mini)",
                      "ctx": 131072, "pt_min": 766, "pt_mean": 1107, "pt_max": 2280, "finish_length": 1,
                      "pt_patch_mean": 2973},
    "patch": {"src": "docs/design/patch_c2f_results_20261211.md (Mac mini agent-workspace), runs in benchmark/exports/eval_v2_20261119/patch_c2f_20261210/",
              "rows": [
                  {"k": "C0", "label": "整图（主表）", "area": [0.059, 0.040, 0.079], "cin": 0.141, "line": [0.070, 0.038, 0.106], "dist": 13.2},
                  {"k": "C1", "label": "原图 + 4 块 patch", "area": [0.023, 0.013, 0.036], "cin": 0.049, "line": [0.034, 0.016, 0.056], "dist": 17.0},
                  {"k": "C2", "label": "原图 + 含金标的 patch（oracle）", "area": [0.025, 0.013, 0.039], "cin": 0.049, "line": [0.036, 0.014, 0.061], "dist": 17.6}],
              "pairs": [
                  {"k": "C1 − C0", "area": [-0.036, -0.055, -0.017], "area_p": "< 0.001", "line": [-0.036, -0.071, -0.005], "line_p": "0.04"},
                  {"k": "C2 − C0", "area": [-0.034, -0.053, -0.016], "area_p": "< 0.001", "line": [-0.034, -0.069, -0.003], "line_p": "0.04"},
                  {"k": "C2 − C1", "area": [0.002, -0.009, 0.013], "area_p": "0.76", "line": [0.002, None, None], "line_p": "0.83"}],
              "frame": {"n": 118, "n_area": 98, "n_line": 20,
                        "rows": [["整图基线 C0", 0.051, 0.102, 0.057], ["C2 按原图坐标读（要求的读法）", 0.030, 0.061, 0.007],
                                 ["C2 按 patch 坐标读", 0.019, 0.071, 0.061]],
                        "centre_in_patch": "64/111", "random": "约 30%"},
              "v1_note": "第一版（整图缩到长边 1024）：缩小整图 + 4 patch 与只有缩小整图面状完全相同（C1 − C3 = 0.000），patch 本身没起作用；Gemma 自选作答图时 239 个有效回答里 229 个选整图。"},
    "nonone": {"src": "docs/design/qwen_nonone_ablation_20261128.md",
               "note": "Qwen3.8-27B 原来答 none 的 75 题去掉 none 选项重跑：IoU 0.133，hit@0.5 12%，中心命中 25%；替换后 260 题 IoU 0.162 → 0.200，闭源 0.40–0.48 不变，排名不变。主表从此统一用无 none 提示词。"},
}

D.update({"built": "2026-12-17", "paired_extra": extra_pairs, "evidence": evidence, "n_boot_extra": N_BOOT, "seed_extra": SEED})
OUT.mkdir(exist_ok=True)
(OUT / DATA_NAME).write_text(json.dumps(D, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
(OUT / "results.html").write_text((HERE / "template.html").read_text(encoding="utf-8").replace("__DATA_URL__", DATA_NAME), encoding="utf-8")
for k, v in extra_pairs.items():
    print(k, {t: (round(x["diff"], 3), [round(c, 3) for c in x["ci"]], round(x["p_perm"], 4)) for t, x in v.items() if "diff" in x},
          round(v["line_mean_dist"]["median_diff"], 2), round(v["line_mean_dist"]["p_wilcoxon"], 4))
for fn in ("results.html", DATA_NAME):
    print(fn, (OUT / fn).stat().st_size, hashlib.sha256((OUT / fn).read_bytes()).hexdigest())
