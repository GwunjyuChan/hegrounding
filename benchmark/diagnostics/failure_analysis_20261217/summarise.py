#!/usr/bin/env python3
"""Tables and figures from item_tags.csv (failure analysis 2026-12-17). Run after tag_failures.py.
Usage (repo root): .venv/bin/python benchmark/diagnostics/failure_analysis_20261217/summarise.py
"""
import csv, json
from collections import Counter, defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent
rows = list(csv.DictReader(open(HERE / "item_tags.csv", encoding="utf-8")))
MAIN = ["Gemini", "Sol", "Claude", "Qwen3.5-27B", "Gemma"]
SUPP = ["Qwen3.5-27B thinking", "Qwen3.8-27B", "Qwen3.5-9B", "Qwen3.5-2B", "OCR 基线"]
NOOUT = {"no_answer", "format", "drew_line"}
AREA = ["ok", "too_large", "too_small", "misaligned", "label", "near_miss", "wrong_place", "no_output"]
LINE = ["ok", "too_short", "too_long", "offset", "drew_box", "wrong_place", "no_output"]
ZH = {"ok": "成功", "too_large": "位置对·画太大", "too_small": "位置对·画太小", "misaligned": "位置对·偏移/形状不对",
      "label": "框了地名文字", "near_miss": "附近找错", "wrong_place": "完全找错", "no_output": "无有效答案",
      "too_short": "只画了一段", "too_long": "太长/绕远", "offset": "附近的另一条线/偏移", "drew_box": "画成了框"}
EN = {"ok": "Success", "too_large": "Right place, too large", "too_small": "Right place, too small",
      "misaligned": "Right place, offset/shape", "label": "Boxed the name label", "near_miss": "Near miss",
      "wrong_place": "Wrong place", "no_output": "No valid answer", "too_short": "Only part of the line",
      "too_long": "Too long / detour", "offset": "Neighbouring line / shifted", "drew_box": "Drew a box"}
COL = {"ok": "#9c9c9c", "too_large": "#257de0", "too_small": "#00b894", "misaligned": "#6a4ce2", "label": "#ee7fac",
       "near_miss": "#f2a600", "wrong_place": "#f47230", "no_output": "#3a3a3a",
       "too_short": "#00b894", "too_long": "#257de0", "offset": "#6a4ce2", "drew_box": "#ee7fac"}
FAM_A = {"too_large": "extent", "too_small": "extent", "misaligned": "extent", "label": "extent",
         "near_miss": "location", "wrong_place": "location", "no_output": "output"}
FAM_L = {"too_short": "extent", "too_long": "extent", "offset": "extent", "drew_box": "output", "wrong_place": "location", "no_output": "output"}


def t(r):
    return "no_output" if r["tag"] in NOOUT else r["tag"]


def counts(models, typ):
    out = {}
    for m in models:
        rr = [r for r in rows if r["model"] == m and r["gold_type"] == typ]
        out[m] = (Counter(t(r) for r in rr), len(rr))
    return out


md = ["# 失败分类结果表（自动生成，summarise.py）\n"]
res = {}
for typ, cats, fam in (("area", AREA, FAM_A), ("line", LINE, FAM_L)):
    for label, models in (("主模型", MAIN), ("补充", SUPP)):
        c = counts(models, typ)
        md.append(f"\n## {'面状' if typ == 'area' else '线状'}题（{typ}）· {label}：每类题数（占比）\n")
        md.append("| 模型 | n | " + " | ".join(ZH[k] for k in cats) + " |")
        md.append("|---|---|" + "---|" * len(cats))
        for m, (cn, n) in c.items():
            md.append(f"| {m} | {n} | " + " | ".join(f"{cn[k]} ({100*cn[k]/n:.0f}%)" for k in cats) + " |")
            res.setdefault(typ, {})[m] = {k: cn[k] for k in cats}
        # failures only, by family
        md.append(f"\n失败题按大类（占该模型失败题的比例）：\n")
        md.append("| 模型 | 失败题数 | 位置对、范围错 | 位置错 | 没答、格式或类型不对 |")
        md.append("|---|---|---|---|---|")
        for m, (cn, n) in c.items():
            f = n - cn["ok"]; fc = Counter()
            for k, v in cn.items():
                if k != "ok": fc[fam[k]] += v
            md.append(f"| {m} | {f} | " + " | ".join(f"{fc[x]} ({100*fc[x]/f:.0f}%)" if f else "0" for x in ("extent", "location", "output")) + " |")

# difficulty x family, main models, area + line pooled per type
LV = {1: "地名直接印在图上", 2: "写法不同/需转换", 3: "要靠相对位置推"}
for typ, fam in (("area", FAM_A), ("line", FAM_L)):
    md.append(f"\n## {'面状' if typ == 'area' else '线状'}题：按难度看位置错的比例（位置错 = 附近找错 + 完全找错，占该难度全部题）\n")
    md.append("| 模型 | " + " | ".join(f"{LV[l]}" for l in (1, 2, 3)) + " |")
    md.append("|---|---|---|---|")
    for m in MAIN:
        cells = []
        for l in (1, 2, 3):
            rr = [r for r in rows if r["model"] == m and r["gold_type"] == typ and int(r["level"]) == l]
            loc = sum(fam.get(t(r)) == "location" for r in rr); ext = sum(fam.get(t(r)) == "extent" for r in rr)
            ok = sum(t(r) == "ok" for r in rr)
            cells.append(f"位置错 {loc}/{len(rr)} ({100*loc/len(rr):.0f}%)，范围错 {100*ext/len(rr):.0f}%，成功 {100*ok/len(rr):.0f}%")
            res.setdefault("by_level", {}).setdefault(typ, {}).setdefault(m, {})[l] = dict(n=len(rr), location=loc, extent=ext, ok=ok)
        md.append(f"| {m} | " + " | ".join(cells) + " |")

# line: drew a box instead of a line
md.append("\n## 线状题画成了框（不论成败）\n")
md.append("| 模型 | 画成框 | 其中失败 |")
md.append("|---|---|---|")
for m in MAIN + SUPP:
    rr = [r for r in rows if r["model"] == m and r["gold_type"] == "line" and r.get("drew_area") == "True"]
    md.append(f"| {m} | {len(rr)} | {sum(t(r) != 'ok' for r in rr)} |")

# items every main model fails
md.append("\n## 五个主模型全部失败的题\n")
for typ in ("area", "line"):
    by = defaultdict(dict)
    for r in rows:
        if r["model"] in MAIN and r["gold_type"] == typ: by[r["event_id"]][r["model"]] = t(r)
    allf = sorted(e for e, d in by.items() if all(v != "ok" for v in d.values()))
    closedf = sorted(e for e, d in by.items() if all(d[m] != "ok" for m in ("Gemini", "Sol", "Claude")))
    md.append(f"- {typ}: 五个主模型都失败 {len(allf)}/{len(by)}；三个闭源都失败 {len(closedf)}/{len(by)}")
    res.setdefault("all_fail", {})[typ] = dict(all5=allf, closed3=closedf)
    lv = Counter(int(next(r["level"] for r in rows if r["event_id"] == e)) for e in closedf)
    md.append(f"  - 三个闭源都失败的题按难度：直接 {lv[1]}、转换 {lv[2]}、相对位置 {lv[3]}")
(HERE / "tables.md").write_text("\n".join(md) + "\n", encoding="utf-8")
json.dump(res, open(HERE / "results.json", "w"), ensure_ascii=False, indent=1)

# ------------------------------------------------------------ figure: stacked bars
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False})
fig, axes = plt.subplots(1, 2, figsize=(11, 3.6), gridspec_kw={"wspace": 0.35})
for ax, typ, cats in ((axes[0], "area", AREA), (axes[1], "line", LINE)):
    c = counts(MAIN, typ)
    for i, m in enumerate(MAIN[::-1]):
        cn, n = c[m]; left = 0
        for k in cats:
            w = 100 * cn[k] / n
            if w:
                ax.barh(i, w, left=left, color=COL[k], height=0.62, edgecolor="white", linewidth=1.5)
                if w >= 6:
                    ax.text(left + w / 2, i, f"{w:.0f}", ha="center", va="center", fontsize=8,
                            color="white" if k in ("too_large", "misaligned", "no_output", "wrong_place") else "#1a1a1a")
            left += w
    ax.set_yticks(range(len(MAIN))); ax.set_yticklabels(MAIN[::-1]); ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, 100); ax.set_xlabel("% of items")
    ax.set_title(f"{'Area' if typ == 'area' else 'Line'} items (n = {c[MAIN[0]][1]})", loc="left", fontsize=10)
    ax.grid(axis="x", color="#e6e6e6", linewidth=0.6); ax.set_axisbelow(True)
    ax.legend(handles=[Patch(color=COL[k], label=EN[k]) for k in cats], loc="upper center",
              bbox_to_anchor=(0.45, -0.2), ncol=3 if typ == "area" else 2, frameon=False, fontsize=8)
fig.savefig(HERE / "fig_failure_shares.png", dpi=200, bbox_inches="tight")
print("ok")
