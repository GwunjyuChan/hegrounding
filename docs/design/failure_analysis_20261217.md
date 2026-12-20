# 失败分析：模型错在哪里（2026-12-17）

最终 260 题，面状题（185）和线状题（75）分开统计，不给混合分。每个模型的每道题都按几何规则自动打一个失败标签，没有调用任何模型、没有花钱。脚本、逐题标签和图都在 `benchmark/diagnostics/failure_analysis_20261217/`：

- `tag_failures.py` → `item_tags.csv`（11 个模型 × 260 题，每行一个标签和所用的几何量）
- `summarise.py` → `tables.md`（全部计数表）、`results.json`、`fig_failure_shares.png`
- `render.py check` → `check_sample.csv` + `check_sample/`（人工抽查）；`render.py gallery` → `fig_examples_area.png`、`fig_examples_line.png`

主模型：Gemini（LOW）、Sol（gpt-6.2-sol）、Claude Opus 5.5、Qwen3.5-27B（不思考）、Gemma 4 26B（宽松解析 + x/y 对调）。补充：Qwen3.5-27B 思考、Qwen3.8-27B、Qwen3.5-9B、Qwen3.5-2B、OCR 基线。

**12-20 更新：** 主模型改用 12-17 主表 `final260_main_20261217`，即 Z0002、Z0009、Z0010 换成 Becker《Croquis der Schlacht bei Zürich》底图、用 Lukaka 的新金标重跑后的预测（金标和线规则来自 `z_croquis_rerun_20261217/`，线状指标来自 `by_type_20261217/`）。新底图原来没有 OCR 结果，用同一个 vision_ocr 补跑了一份，放在 `ocr_cache_extra/`。这三题主模型的标签变了 9 个，下面的数字都已更新，结论不变。**补充模型没有在这三题上重跑**，仍然是旧底图、旧金标和旧标签。

## 结论

1. **闭源模型几乎总能找到地方，错在范围画得不对。** 面状题里，Gemini、Sol、Claude 的失败有 86%–93% 是“位置对、范围错”，真正找错地方的只有 4%–12%（Gemini 106 道失败题里只有 4 道）。线状题同样，闭源失败里几乎没有“完全找错”。
2. **三家闭源的范围错法不一样。** Gemini 和 Claude 倾向画太大（22% 和 21% 的面状题，预测面积中位数是金标的 2.7 倍和 3.6 倍）；Sol 更常画太小（19%，面积中位数只有金标的 0.27 倍），多半是只框了地物符号或地名，而金标画的是整片区域。
3. **开源模型的主要问题是找错地方。** Qwen3.5-27B 面状失败里 37% 是位置错，Gemma 是 62%；线状题 Qwen3.5-27B 有 39%、Gemma 有 55% 的题完全找错。
4. **地名写法对不上，主要伤的是开源模型的定位。** Qwen3.5-27B 的面状位置错，在地名直接印在图上的题里是 27%，写法不同、需要转换的题里升到 45%；闭源三家在三种难度上的位置错都不超过 12%。闭源在“需转换”题上成功率也下降（Gemini 50% → 28%），但多出来的是范围错，不是位置错。
5. **把地名文字当成目标** 是一个独立的错误类型：闭源各有 4%–6% 的面状题框的是印刷的地名而不是地图符号（例图 Belfort）。这是下限，OCR 没认出的标签不会被算进来。
6. **线状题里画成框** 是开源模型的大问题：Gemma 36%、Qwen3.5-27B 23% 的线状题交的是框不是线（闭源 5%–9%）。
7. **有一批题谁都做不对。** 71 道面状题三家闭源全部失败（其中直接 28、转换 22、相对位置 21），69 道五个主模型全部失败；线状题只有 4 道。逐题清单和金标核查见文末附录。
8. **小模型和格式问题**（补充）：Qwen3.5-9B 和 2B 的面状题有 44% 没有有效答案（9B 用自己的 0–1000 坐标 / bbox_2d 格式，2B 把面画成线或无限重复）；Gemma 有 20 道面状题答了 none。

![各模型失败类别占比](../../benchmark/diagnostics/failure_analysis_20261217/fig_failure_shares.png)

## 分类规则

**面状题**（G = 金标区域，P = 预测区域，按像素掩码算）：

| 标签 | 规则 |
|---|---|
| 成功 | IoU ≥ 0.5 |
| 框了地名文字 | 预测框和某个 OCR 文字框的 IoU ≥ 0.3，大部分在金标外（精确率 < 0.5），且离目标不远 |
| 位置对·画太大 | 与金标重叠，覆盖金标 ≥ 50%，但面积 > 金标 2 倍 |
| 位置对·画太小 | 与金标重叠，自身 ≥ 50% 落在金标里，但面积 < 金标一半 |
| 位置对·偏移/形状不对 | 其他有重叠但 IoU < 0.5 的情况 |
| 附近找错 | 没有重叠，中心距离 ≤ 3 倍金标等效直径 |
| 完全找错 | 没有重叠，更远 |
| 无有效答案 | 答 none、无法解析、或在面状题上画了线 |

**线状题**（τ = 每张图的线规则半宽，指标同 12-09 分类型报告）：成功 = F1@τ ≥ 0.5；画成了框 = 失败且交的是框；只画了一段 = 精确率@τ ≥ 0.5 但召回率 < 0.5；太长/绕远 = 召回率 ≥ 0.5 但精确率 < 0.5；附近的另一条线/偏移 = F1@4τ ≥ 0.5；完全找错 = F1@4τ < 0.5。

大类：位置对、范围错 =（画太大、画太小、偏移/形状、框了地名；线：一段、太长、附近的线）；位置错 =（附近找错、完全找错）；没答、格式或类型不对 =（无有效答案；线：画成框）。

## 主模型结果

**面状题（185）**

| 模型 | 成功 | 画太大 | 画太小 | 偏移/形状 | 框了地名 | 附近找错 | 完全找错 | 无有效答案 |
|---|---|---|---|---|---|---|---|---|
| Gemini | 43% | 22% | 6% | 18% | 6% | 2% | 0% | 2% |
| Sol | 38% | 11% | 19% | 19% | 4% | 4% | 2% | 2% |
| Claude | 36% | 21% | 4% | 25% | 5% | 7% | 1% | 2% |
| Qwen3.5-27B | 14% | 24% | 1% | 23% | 4% | 11% | 21% | 3% |
| Gemma | 2% | 4% | 3% | 15% | 4% | 19% | 42% | 11% |

**线状题（75）**

| 模型 | 成功 | 一段 | 太长 | 附近的线/偏移 | 画成框 | 完全找错 | 无有效答案 |
|---|---|---|---|---|---|---|---|
| Gemini | 87% | 0% | 1% | 7% | 5% | 0% | 0% |
| Sol | 84% | 3% | 1% | 7% | 5% | 0% | 0% |
| Claude | 73% | 1% | 3% | 12% | 9% | 1% | 0% |
| Qwen3.5-27B | 20% | 1% | 1% | 16% | 23% | 39% | 0% |
| Gemma | 4% | 0% | 0% | 4% | 36% | 55% | 1% |

**面状题按难度看位置错**（附近找错 + 完全找错，占该难度全部题）

| 模型 | 直接印在图上（94） | 写法不同/需转换（40） | 要靠相对位置推（51） |
|---|---|---|---|
| Gemini | 1% | 5% | 2% |
| Sol | 7% | 8% | 4% |
| Claude | 6% | 5% | 12% |
| Qwen3.5-27B | 27% | 45% | 31% |
| Gemma | 61% | 60% | 61% |

Gemma 在三种难度上都一样差，说明它的问题在更前面（看不清图、坐标乱），还轮不到地名匹配。补充模型和计数见 `tables.md`。

## 典型例图

绿色实线是金标，红色虚线是预测。

![面状题例图](../../benchmark/diagnostics/failure_analysis_20261217/fig_examples_area.png)

![线状题例图](../../benchmark/diagnostics/failure_analysis_20261217/fig_examples_line.png)

## 人工抽查

从主模型的失败题里按类别分层随机抽了 32 个（种子 20261217），逐张看图（`check_sample.csv`）：23 个标签完全对，6 个部分对，3 个错。根据抽查改了两条规则后重跑：

- “框了地名”原来会把金标本身就包含地名的题算进来（Summerville），现在要求预测大部分在金标外。
- 线状题交框的情况原来混在“一段 / 太长”里，现在单独成类。

还剩的局限：

- 线状题的“偏移”多半不是同一条线平移，而是**旁边一条平行或相交的街道/道路**（3 个里 2 个），所以改叫“附近的另一条线”。语义上它是找错了对象，几何上离得近。
- “画太小”里有一部分其实是框了大区域里面印的地名或符号（Côte de Jumont），OCR 没认出来时规则分不出来，所以“框了地名”是下限。
- “附近找错”里有的是框了文中提到的另一个地名（如 la Lairesse）。用 OCR 文字匹配文中地名只能自动认出 13 个（主模型合计），是明显的下限，正文里只作例子，不报比例。
- 金标有时画得比符号宽（如 Woodstock 的震中），这时“画太小”有一部分要归到金标口径，而不是模型错误。

## 附录：三家闭源全错的 71 道面状题

按三家里最好的 IoU 从高到低排。清单 `closed_all_fail_area.csv`（含面积比、审核备注），逐题对比图 `closed_all_fail_sheets/sheet_01–06.png`（绿 = 金标，蓝 = Gemini，橙 = Sol，紫 = Claude）。脚本 `closed_all_fail.py`。

看图的大致情况：

- **18 道是卡在阈值上**：最好的 IoU 在 0.40–0.50 之间，三家都找到了地方，只是框没贴合。这类不是金标错，而是 hit@0.5 这个阈值本身的问题；看平均 IoU 不受影响。
- **29 道三家答案彼此很一致、却都和金标差得远**（三家两两 IoU 的平均 ≥ 0.3，且比与金标的最好 IoU 高 0.15 以上，表中题号加粗）。这些最值得核对，但原因分两种：
  - 模型共同的习惯：把地名文字连同符号一起框进去，金标只画了符号。例子有 Belfort（NC2-SP-057）、St. Boes（MF0033）、St. James Church（NC2-DS-033）、Marengo（MF0006）、Crézancy（NC-WW1-046）、Anjer 附近的海岸（NC2-DS-042）。这种是模型错，金标没问题。
  - 金标的范围口径和三家都不一样，可能需要核对（6 道）：MF0083（三家都指向 R 炮位，和金标完全不重叠）、MF0138（三家都标在修道院和棱堡一带，金标在 St. Martin 郊区）、MF0077（金标是一大片区域，三家都只框了中间的部队）、NC2-PH-011（金标是一整片街区，三家都只框了 23 号病例点）、NC-WW1-014（图上有两处渡河点，金标只标了一处，三家都把两处一起框进去）、NC-SF-011（金标是街区里的一栋楼，三家都框了整个街区）。
  - 还有一些是模型自己框偏了，金标没问题，比如 MF0121（金标是 Gr. Romstedt 村，三家都框在村子南边）。
- 其余题的三家答案各不相同，更像是真的难。

对“闭源错在范围”这条结论来说，就算把这 6 道都算成金标有问题，也只占闭源面状失败题（106–119 道）的约 5%，结论不变。这 6 道在 sheet_05（#58）和 sheet_06（#64、#67、#69、#70、#71）里。

| # | 题号 | 难度 | Gemini | Sol | Claude | 三家彼此 IoU | 问题 |
|---|---|---|---|---|---|---|---|
| 1 | MF0016 | 转换 | 0.14 太小 | 0.32 太小 | 0.50 偏移 | 0.315 | Where did the remainder of the garrison take refuge when the town was  |
| 2 | NC2-PH-038 | 转换 | 0.29 太小 | 0.06 太小 | 0.50 偏移 | 0.281 | Where did the attack of extraordinary severity take place in June, cut |
| 3 | MF0075 | 直接 | 0.20 太小 | 0.49 偏移 | 0.47 偏移 | 0.471 | From which place did the Emperor order Marmont to debouch? Mark the lo |
| 4 | NC2-DS-009 | 直接 | 0.48 偏移 | 0.08 偏移 | 0.00 附近 | 0.009 | Which was almost the first building attacked by the fire on the north  |
| 5 | NC2-PH-045 | 转换 | 0.48 太大 | 0.01 太小 | 0.42 太大 | 0.225 | In which parish did the noxious quality of the domestic water raise th |
| 6 | NC2-DS-002 | 转换 | 0.47 偏移 | 0.47 偏移 | 0.13 偏移 | 0.388 | Which church had the fire already burned by the time Pepys spoke to th |
| 7 | NC2-SP-004 | 转换 | 0.47 太大 | 0.47 偏移 | 0.09 偏移 | 0.154 | From which gate was the signal given that let the vanguard of the Vers |
| 8 | NC2-PH-037 | 直接 | 0.42 偏移 | 0.47 偏移 | 0.23 偏移 | 0.412 | Where did the constable live whose case was the first to show no conne |
| 9 | NC2-SP-039 | 相对位置 | 0.26 偏移 | 0.46 太小 | 0.05 偏移 | 0.094 | Where did President Loubet's carriage stand waiting at the close of th |
| 10 | MF0136 | 直接 | 0.38 偏移 | 0.33 偏移 | 0.45 偏移 | 0.363 | Beyond which village did the battery on the left advance? Mark the loc |
| 11 | NC2-DS-052 | 转换 | 0.45 太大 | 0.15 太大 | 0.23 太大 | 0.353 | To which building did the fire leap across Otis Street? |
| 12 | NC-SF-007 | 相对位置 | 0.44 偏移 | 0.00 附近 | 0.00 附近 | 0.0 | Where did the ground settle about 5 feet? Mark the location. |
| 13 | **NC2-DS-034** | 直接 | 0.43 太大 | 0.37 太大 | 0.35 太大 | 0.726 | Where, besides Hampstead Mall, did the authorities hastily put up wood |
| 14 | NC2-DS-013 | 相对位置 | 0.40 太大 | 0.27 偏移 | 0.43 太大 | 0.442 | Where did the right column of the fire start? |
| 15 | NC2-SP-032 | 相对位置 | 0.09 偏移 | 0.31 太小 | 0.42 太小 | 0.241 | Where did the Marshalsmen and Conductors range themselves on each side |
| 16 | NC2-SP-023 | 直接 | 0.42 太大 | 0.38 偏移 | 0.10 太大 | 0.203 | To which building was the Body conveyed on the night of 17 November an |
| 17 | **NC2-DS-023** | 直接 | 0.40 太大 | 0.33 太大 | 0.41 太大 | 0.69 | Where did the great victory over the fire begin? |
| 18 | NC2-DS-047 | 相对位置 | 0.29 太大 | 0.40 偏移 | 0.31 太大 | 0.203 | Where did Pepys and his party stay until it was almost dark, watching  |
| 19 | **NC2-DS-027** | 相对位置 | 0.24 太大 | 0.40 太大 | 0.22 太大 | 0.682 | Where was the fire finally subdued? |
| 20 | **NC2-SP-017** | 直接 | 0.38 太大 | 0.35 太大 | 0.21 偏移 | 0.694 | Where did the rioters attack the chapels and dwelling-houses of the Ca |
| 21 | NC-WW1-049 | 转换 | 0.11 地名 | 0.23 偏移 | 0.38 偏移 | 0.326 | Where was the citadel of great strength captured by the 78th Division  |
| 22 | **NC-WW1-021** | 相对位置 | 0.23 太大 | 0.26 太大 | 0.38 太大 | 0.591 | Where was the town taken by the troops of the division who pushed down |
| 23 | NC2-SP-047 | 直接 | 0.37 太小 | 0.00 附近 | 0.05 偏移 | 0.0 | Where were the two commissioners to meet before surveying the dividing |
| 24 | **MF0041** | 相对位置 | 0.37 太大 | 0.30 太大 | 0.27 太大 | 0.797 | In what space were the Prussians of Hohenlohe's main body encamped? Ma |
| 25 | **NC2-PH-002** | 直接 | 0.32 太大 | 0.23 太大 | 0.37 太大 | 0.583 | Where was the vessel that had lost a crew member to cholera on the pas |
| 26 | **Z0002** | 转换 | 0.35 偏移 | 0.37 太大 | 0.30 太大 | 0.551 | Where did the three Russian battalions that Gazan surrounded make thei |
| 27 | NC2-PH-035 | 转换 | 0.37 画线 | 0.34 画线 | 0.24 偏移 | 0.503 | Where were the older and the newer water-arts that together supplied a |
| 28 | MF0046 | 直接 | 0.27 偏移 | 0.34 太小 | 0.32 偏移 | 0.339 | No farther than which village did the outposts of the leading division |
| 29 | **NC-WW1-034** | 相对位置 | 0.19 地名 | 0.19 地名 | 0.34 太大 | 0.609 | Where was the advance held up by machine-gun fire when Private Bart si |
| 30 | NC2-PH-028 | 转换 | 0.23 偏移 | 0.34 偏移 | 0.21 偏移 | 0.45 | Where was the only well within the infected district? |
| 31 | NC2-DS-048 | 相对位置 | 0.33 太大 | 0.23 偏移 | 0.04 偏移 | 0.173 | At which street corner did the heat bake the inner finish of the store |
| 32 | MF0008 | 转换 | 0.33 太大 | 0.11 偏移 | 0.21 太大 | 0.269 | On the morning after the battle, what did Bonaparte make preparations  |
| 33 | MF0101 | 直接 | 0.01 地名 | 0.32 偏移 | 0.03 地名 | 0.211 | Which point did Oudinot choose for the passage of the Berezina? Mark t |
| 34 | MF0022 | 直接 | 0.00 附近 | 0.00 画线 | 0.31 太大 | 0.093 | Where did Lannes bring his corps into line about ten o'clock? Mark the |
| 35 | MF0034 | 相对位置 | 0.15 地名 | 0.31 偏移 | 0.18 太大 | 0.254 | Where did Hill force the passage of the Gave? Mark the location. |
| 36 | NC2-SP-028 | 相对位置 | 0.15 画线 | 0.31 偏移 | 0.16 画线 | 0.342 | Where did the 1st Battalion Grenadier Guards form between the Fusilier |
| 37 | MF0047 | 直接 | 0.30 太大 | 0.12 太大 | 0.17 太大 | 0.319 | From which village did a strong Prussian force make yet another desper |
| 38 | **MF0078** | 直接 | 0.30 偏移 | 0.10 偏移 | 0.27 偏移 | 0.484 | After the Striesowitz Berg was taken, towards which village did the al |
| 39 | **NC2-SP-054** | 转换 | 0.30 太大 | 0.30 太大 | 0.30 太大 | 0.914 | Which territory does the Principality restore to the Emperor of Russia |
| 40 | **MF0026** | 相对位置 | 0.30 偏移 | 0.25 偏移 | 0.27 太小 | 0.661 | Towards which point did Merle's three regiments direct their advance?  |
| 41 | NC2-SP-003 | 转换 | 0.18 偏移 | 0.30 偏移 | 0.03 偏移 | 0.108 | Which burial ground was taken at eleven o'clock during the assault on  |
| 42 | MF0013 | 转换 | 0.23 太大 | 0.28 太大 | 0.14 太大 | 0.419 | Which post in advance of the town were the operations on the isthmus c |
| 43 | MF0117 | 转换 | 0.26 偏移 | 0.27 太小 | 0.19 偏移 | 0.128 | Where were the two advanced companies of the 1st battalion 95th rifles |
| 44 | **MF0006** | 直接 | 0.27 太大 | 0.27 太大 | 0.20 太大 | 0.532 | Where is the town of Marengo, from which the battle takes its name? Ma |
| 45 | **MF0035** | 相对位置 | 0.27 偏移 | 0.24 偏移 | 0.27 偏移 | 0.821 | Where was the enemy's left when the 6th and Light divisions crossed in |
| 46 | **NC2-DS-044** | 直接 | 0.26 地名 | 0.25 地名 | 0.18 地名 | 0.54 | Which village was submerged at 1 hr. on 27 August? |
| 47 | NC2-DS-006 | 直接 | 0.20 太大 | 0.26 太小 | 0.11 偏移 | 0.157 | Where did the house stand whose escape from the fire was called a marv |
| 48 | **NC2-DS-045** | 直接 | 0.22 地名 | 0.24 地名 | 0.07 太大 | 0.456 | Which low-lying town was nearly wholly swept away by a wave at about 6 |
| 49 | NC-SF-010 | 转换 | 0.24 偏移 | 0.00 附近 | 0.06 偏移 | 0.146 | Where was the old hotel, stiffened with cross walls, that was complete |
| 50 | NC2-DS-030 | 直接 | 0.22 地名 | 0.08 太小 | 0.23 太小 | 0.177 | Where was the centre of the larger epicentral tract? |
| 51 | NC-SF-008 | 转换 | 0.22 偏移 | 0.16 偏移 | 0.11 太大 | 0.324 | Where was the Hall of Justice, largely wrecked by the earthquake? Mark |
| 52 | NC2-DS-049 | 相对位置 | 0.22 太大 | 0.20 偏移 | 0.05 偏移 | 0.167 | Near which street corner did a fire start a few minutes after the shoc |
| 53 | NC2-SP-019 | 相对位置 | 0.00 附近 | 0.22 偏移 | 0.00 附近 | 0.073 | Where were the three houses with all the materials of the distiller's  |
| 54 | MF0081 | 相对位置 | 0.01 偏移 | 0.14 偏移 | 0.21 偏移 | 0.167 | Where, on the Russian right, was the regiment of Polish cavalry posted |
| 55 | **MF0023** | 直接 | 0.20 太大 | 0.07 偏移 | 0.00 画线 | 0.383 | Where had Victor taken up a position while the Austrians were deployin |
| 56 | MF0021 | 转换 | 0.00 附近 | 0.00 附近 | 0.20 太大 | 0.192 | At daybreak on the 14th, from what work on the right bank did the Aust |
| 57 | MF0135 | 相对位置 | 0.19 偏移 | 0.13 偏移 | 0.00 找错 | 0.185 | Down to which bridge does the ground fall away on every side from Znai |
| 58 | **NC-WW1-014** | 相对位置 | 0.19 太大 | 0.17 太大 | 0.18 太大 | 0.883 | Where was the crossing forced, after heavy losses, on the night of Nov |
| 59 | **NC2-DS-042** | 直接 | 0.12 地名 | 0.11 地名 | 0.17 地名 | 0.459 | Where did the first large wave reach the Java shore, destroying many h |
| 60 | **NC-WW1-046** | 直接 | 0.14 太大 | 0.16 太大 | 0.15 地名 | 0.817 | Where was the town that was never captured by the Germans? Mark the lo |
| 61 | NC2-SP-005 | 转换 | 0.15 太小 | 0.08 太小 | 0.16 太小 | 0.131 | Which entrance did the Versaillese cannonade at six o'clock until it g |
| 62 | **NC2-SP-057** | 直接 | 0.12 太大 | 0.13 地名 | 0.15 地名 | 0.805 | Which town and fortifications shall France retain in exchange? |
| 63 | NC-SF-012 | 转换 | 0.14 太大 | 0.09 偏移 | 0.14 太大 | 0.159 | Where was the fifteen-story Call Building, whose greatest damage was f |
| 64 | **MF0077** | 直接 | 0.13 太小 | 0.12 太小 | 0.12 太小 | 0.492 | Where was the centre of the allies who faced Vandamme across the Tepli |
| 65 | **MF0121** | 直接 | 0.11 偏移 | 0.00 附近 | 0.00 附近 | 0.398 | Around which village had Gravert begun to take up a position facing th |
| 66 | **MF0033** | 直接 | 0.09 地名 | 0.05 地名 | 0.09 地名 | 0.8 | What did Beresford carry with the 4th division after an obstinate resi |
| 67 | **NC-SF-011** | 转换 | 0.06 太大 | 0.08 太大 | 0.08 太大 | 0.735 | Where were the appraisers' stores, which the fire did not succeed in e |
| 68 | **NC2-DS-033** | 直接 | 0.08 地名 | 0.00 找错 | 0.02 偏移 | 0.355 | Which church, a mile beyond the Otranto club-house, was practically de |
| 69 | **NC2-PH-011** | 相对位置 | 0.03 太小 | 0.04 太小 | 0.07 太小 | 0.449 | Where did the twenty-third case occur? |
| 70 | **MF0138** | 相对位置 | 0.01 偏移 | 0.00 偏移 | 0.00 附近 | 0.592 | After carrying the convent and redoubt, where did the assailants push  |
| 71 | **MF0083** | 转换 | 0.00 附近 | 0.00 附近 | 0.00 附近 | 0.545 | From where did Bennigsen direct the fire of a powerful battery against |
