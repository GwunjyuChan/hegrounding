#!/usr/bin/env python3
"""Markdown tables from results.json (by_type_20261209)."""
import json
from pathlib import Path
r = json.load(open(Path(__file__).resolve().parent / "results.json"))
S, P, D = r["summary"], r["paired"], r["difficulty"]
MAIN = ["Gemini", "Sol", "Claude", "Qwen3.5-27B", "Gemma"]
SUPP = ["Qwen3.8-27B", "Qwen3.5-27B thinking", "Qwen3.5-9B", "Qwen3.5-2B", "OCR 基线", "OCR 基线（地图中心兜底）", "OCR oracle"]
ci = lambda d, k="mean", f="{:.3f}": f"{f.format(d[k])} [{f.format(d['ci'][0])}, {f.format(d['ci'][1])}]"
pf = lambda p: "< 0.001" if p < 0.001 else f"{p:.3f}"
def dist(d):
    f = lambda x: "无预测" if x >= 999 else f"{x:.2f}%"
    return f"{f(d['median'])} [{f(d['ci'][0])}, {f(d['ci'][1])}]"
def area(names):
    o = ["| 模型 | 平均 IoU [95% CI] | hit@0.5 [95% CI] | 中心在区域内 | Boundary IoU | 无预测 |", "|---|---|---|---|---|---|"]
    for n in names:
        a = S[n]["area"]
        o.append(f"| {n} | {ci(a['iou'])} | {ci(a['hit'])} | {a['cin']['mean']:.3f} | {a['biou']['mean']:.3f} | {a['n_no_pred']} |")
    return "\n".join(o)
def line(names):
    o = ["| 模型 | 平均距离 中位数 [95% CI] | Hausdorff 中位数 | 平均距离 ≤ τ 的比例 | 精确率@τ | 召回率@τ | F1@τ [95% CI] | 缓冲 IoU@τ（参考） | 画成框 / 无预测 |", "|---|---|---|---|---|---|---|---|---|"]
    for n in names:
        l = S[n]["line"]
        h = l["hausdorff_pct"]["median"]
        o.append(f"| {n} | {dist(l['mean_dist_pct'])} | {h:.2f}% | {l['within_tau']['mean']:.3f} | {l['P@1.0']['mean']:.3f} | {l['R@1.0']['mean']:.3f} | {ci(l['F1@1.0'])} | {l['IoU@1.0']['mean']:.3f} | {l['n_pred_polygon']} / {l['n_no_pred']} |")
    return "\n".join(o)
def sweep(names):
    o = ["| 模型 | F1 ×0.5 | F1 ×1 | F1 ×2 | F1 ×4 | 缓冲 IoU ×0.5 | ×1 | ×2 | ×4 |", "|---|---|---|---|---|---|---|---|---|"]
    for n in names:
        l = S[n]["line"]
        o.append(f"| {n} | " + " | ".join(f"{l[f'F1@{m}']['mean']:.3f}" for m in (0.5, 1.0, 2.0, 4.0)) + " | " + " | ".join(f"{l[f'IoU@{m}']['mean']:.3f}" for m in (0.5, 1.0, 2.0, 4.0)) + " |")
    return "\n".join(o)
def pairs():
    o = ["| 比较 | 面状 IoU 差 [95% CI]，p | 线状 F1@τ 差 [95% CI]，p | 线状 平均距离 差的中位数，Wilcoxon p | 线状 缓冲 IoU 差，p |", "|---|---|---|---|---|"]
    for k, v in P.items():
        a, f, d, i = v["area_iou"], v["line_F1"], v["line_mean_dist"], v["line_iou"]
        o.append(f"| {k} | {a['diff']:+.3f} [{a['ci'][0]:+.3f}, {a['ci'][1]:+.3f}]，{pf(a['p_perm'])} | {f['diff']:+.3f} [{f['ci'][0]:+.3f}, {f['ci'][1]:+.3f}]，{pf(f['p_perm'])} | {d['median_diff']:+.2f} 个百分点，{pf(d['p_wilcoxon'])} | {i['diff']:+.3f}，{pf(i['p_perm'])} |")
    return "\n".join(o)
def diff(split):
    o = [f"| 模型 | 面状 IoU 难 / 易（n {D['Gemini'][split]['polygon']['n'][0]} / {D['Gemini'][split]['polygon']['n'][1]}） | 差 [地图聚类 CI] | MWU p / 地图置换 p | 面状 hit@0.5 难 / 易（Fisher p） | 线状 F1@τ 难 / 易（n {D['Gemini'][split]['line']['n'][0]} / {D['Gemini'][split]['line']['n'][1]}） | 差 [地图聚类 CI] | MWU p / 地图置换 p | 线状 平均距离中位数 难 / 易（MWU p） |", "|---|---|---|---|---|---|---|---|---|"]
    for n in D:
        a, l = D[n][split]["polygon"], D[n][split]["line"]
        i, h, f, md = a["iou"], a["hit"], l["F1@1.0"], l["mean_dist_pct"]
        o.append(f"| {n} | {i['g1']:.3f} / {i['g0']:.3f} | {i['diff']:+.3f} [{i['ci_cluster'][0]:+.3f}, {i['ci_cluster'][1]:+.3f}] | {pf(i['p_mwu'])} / {pf(i['p_perm_map'])} | {h['g1']:.3f} / {h['g0']:.3f}（{pf(h['p_fisher'])}） | {f['g1']:.3f} / {f['g0']:.3f} | {f['diff']:+.3f} [{f['ci_cluster'][0]:+.3f}, {f['ci_cluster'][1]:+.3f}] | {pf(f['p_mwu'])} / {pf(f['p_perm_map'])} | {md['g1_median']:.2f}% / {md['g0_median']:.2f}%（{pf(md['p_mwu'])}） |")
    return "\n".join(o)
T = {"AREA_MAIN": area(MAIN), "AREA_SUPP": area(SUPP), "LINE_MAIN": line(MAIN), "LINE_SUPP": line(SUPP),
     "SWEEP_MAIN": sweep(MAIN), "SWEEP_SUPP": sweep(SUPP), "PAIRS": pairs(), "DIFF_B": diff("B"), "DIFF_A": diff("A")}
for k, v in T.items():
    print(f"<!-- {k} -->\n{v}\n")
