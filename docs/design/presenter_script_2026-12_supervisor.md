# Presenter Script — December Supervisor Meeting

2026-11-29; restructured 2026-12-03; OCR backup slide added 2026-12-03 (structure follows the 26 Aug and 28 Oct decks: outline → task → benchmark → results → summary → next steps; content shows the results of August–December) · Lukaka · Online version: https://claude.ai/artifact/GKzBPSFcQtGgT4tg6FjRud (synced 2026-12-03)

Deck: `slides/2026-12_supervisor/slides_2026-12_supervisor.pptx`. Main results come from the official main table of 29 Nov (`docs/design/eval_final260_main_results_20261129.md`). The model-size finding comes from `qwen_size_scaling_results_20261130.md` and the language finding from `language_ablation_results_20261130.md`. The positioning table comes from `dataset_assessment_20261124.md` section 5.

## Timing

The 16 main slides take about 19 minutes at a calm pace. The 8 backup slides are only opened when asked.

| # | Slide | Time | Running total |
| --- | --- | --- | --- |
| 1 | Title | 0:20 | 0:20 |
| 2 | Today's outline | 0:30 | 0:50 |
| 3 | Why ground events on historical maps | 1:15 | 2:05 |
| 4 | A new task (positioning) | 1:00 | 3:05 |
| 5 | Task | 1:30 | 4:35 |
| 6 | Benchmark at a glance | 1:15 | 5:50 |
| 7 | Building the benchmark | 1:00 | 6:50 |
| 8 | Difficulty | 1:30 | 8:20 |
| 9 | Evaluation | 1:15 | 9:35 |
| 10 | Main results | 1:15 | 10:50 |
| 11 | Finding 1: find the place, extent is the challenge | 1:30 | 12:20 |
| 12 | Finding 2: difficulty levels | 1:15 | 13:35 |
| 13 | Finding 3: model size | 1:15 | 14:50 |
| 14 | Finding 4: language | 1:00 | 15:50 |
| 15 | Summary: three questions, three answers | 1:15 | 17:05 |
| 16 | Next steps + decisions | 1:30 | 18:35 |

If time is short, skip slide 7. Say one sentence instead: "every question and geometry was checked by hand." That brings it to about 17.5 minutes.

## Script: Part 1 — Motivation & Task (slides 1–5)

**Slide 1 — Title (0:20)**

Good morning. Today I'd like to show you what I achieved from August to December. There are three parts: a new benchmark for grounding historical events on historical maps, the results for five vision–language models, and the plan for December.

**Slide 2 — Today's outline (0:30)**

I'll go in four steps. First, why this task matters and what is new about it. Then the benchmark itself. Then the results, as four findings. And finally the next steps.

**Slide 3 — Why ground events on historical maps (1:15)**

Why is this task interesting? Historical sources describe places in words, for example: "nearly the whole of the 31st Infantry were concealed in Brasenose Street." That is from the Peterloo massacre in Manchester, 1819. Many of these streets and positions were renamed or no longer exist, so a modern geocoder cannot find them. The map drawn at the time is often the only reference.

Vision–language models claim to ground language in images, but they are mostly tested on modern photos and modern maps. So my question is: can a model read a historical passage and mark where the event happened, on the map of its time? The green line on the right is the gold answer for this example.

**Slide 4 — A new task (1:00)**

How does this compare with existing map benchmarks? FRIEDA, OmniMapBench and MapRef are three recent ones. They use modern or generated maps. They ask a question or give a short referring expression. And except for MapRef, they score a text answer.

This benchmark is different on every row. It uses real historical scans from 1799 to 1919. The input is a historical narrative paragraph, verbatim, in English, French or German. The answer is a region or a line on the map, scored by overlap. To our knowledge, it is the first benchmark that asks a model to read a historical narrative and draw where the event happened on the map of its time.

**Slide 5 — Task (1:30)**

Formally: given a historical map, a passage and a question about one event detail, the model outputs one region or one line on the map. In August the task was a place name and one point. Now the input is a full narrative passage, and the output is a region or a line.

Here is one example. The map is the 1856 cholera map of Oxford. The passage is the full paragraph, verbatim. The question is: where was the third greatest number of cases per thousand, after the gaol and the parish ranked next to it? You cannot answer this from the map alone. You have to read the text: the gaol is first, St Thomas's is second, and New Hincksey is third. Then you find New Hincksey on the map.

The model answers with one JSON object, either a box or a line. The green box is the gold region. Every model gets exactly the same prompt, one call per question, and no examples.

## Script: Part 2 — Benchmark (slides 6–9)

**Slide 6 — Benchmark at a glance (1:15)**

Here is the benchmark at a glance. It has 260 questions on 81 historical maps, from 1799 to 1919. There are four event categories: armed conflict 98, socio-political events 56, disasters 57 and public health 49. All four use the same inclusion rule.

The answers are 154 boxes, 31 polygons and 75 lines. The passages are 183 verbatim paragraphs in their original language: 237 questions in English, 16 in French and 7 in German.

**Slide 7 — Building the benchmark (1:00)**

The construction is text first, in four steps. First a verbatim public-domain passage. Then one question per event detail, and the question never describes the map. Then an AI assistant drafts a box or a line as a starting point. Finally, every question and every geometry is reviewed by hand; 150 of the 260 gold geometries were corrected in that review. Every figure in this deck is drawn directly from the gold and prediction files.

**Slide 8 — Difficulty (1:30)**

Difficulty is one feature with three levels, ordered by how you find the answer on the map.

- Level 1: the name is printed on the map as in the text, for example New Hincksey. 133 questions.
- Level 2: the name has to be converted. The map uses a different spelling, another language, an old name, or only a legend letter. 51 questions.
- Level 3: you need a relation, like a direction, a distance, "between", or a part of something. For example "pushed down the hill to the isthmus". 76 questions.

The decision order is fixed, so an annotator or an agent can apply it. First ask whether a relation is needed; if yes, it is level 3. If not, ask whether the name is printed as in the text; if yes, level 1, otherwise level 2.

**Slide 9 — Evaluation (1:15)**

The main metric is mean IoU between the predicted region and the gold region. I also report hit at 0.5, the share of answers with IoU of at least 0.5, and whether the centre of the answer falls inside the gold region. All models get the same prompt, and one parsing rule is used for all.

For line answers, I buffer both lines before computing IoU. The buffer depends on the map scale: 100 metres on battlefield maps, 30 metres on city maps, and 1 percent of the diagonal on regional maps. The half-width is 1.5 times the 90th percentile of human tracing deviation. So a line in the right place, with normal tracing error, still gets an IoU above 0.5.

## Script: Part 3 — Results (slides 10–15)

**Slide 10 — Main results (1:15)**

Now the results on all 260 questions. Gemini is best with 0.480, then gpt-6.2-sol with 0.449, and Claude Opus with 0.396. The two open models are far behind: Qwen 0.200 and Gemma 0.051. Every neighbouring pair is significantly different in a paired test on the same questions. Even the best model has fewer than half of its answers above IoU 0.5. The next four slides explain what is behind these numbers.

**Slide 11 — Finding 1: closed models find the place; the extent is the challenge (1:30)**

The light bars show how often the centre of the answer is inside the gold region: about 71 percent for Gemini and Sol. The dark bars show how often IoU is at least 0.5: only about 46 to 48 percent. The gap is about 25 points for all three closed models. For Gemini, the median centre distance is only 0.64 percent of the image diagonal, about 86 metres on the ground. So the models usually know where the place is. The challenge is drawing the exact extent.

On the right is Peterloo, "the 31st Infantry were concealed in Brasenose Street". All three closed models trace the right street, with IoU between 0.82 and 0.89. Qwen draws a box over the block.

**Slide 12 — Finding 2: the difficulty levels separate the open model (1:15)**

Here is the mean IoU by difficulty level. Qwen, the red line, drops step by step: 0.25, 0.17, 0.13. The trend is significant, p below 0.001. On area questions alone it is even clearer: 0.27, 0.18, 0.08. So the difficulty design measures what it should for a model that still struggles to find the place. The closed models read printed names well, so they stay flat across the levels.

**Slide 13 — Finding 3: open-model performance grows with model size (1:15)**

How much does model size matter? I ran two smaller Qwen models on the same 260 questions, with the same prompt and the same scoring. Qwen3.8-27B answers every question and reaches 0.200. The 9B model reaches 0.054 and the 2B model 0.025. Both steps are significant in a paired test. The small models almost never reach IoU 0.5.

Qwen3.8 has no 9B or 2B version, so the smaller models are Qwen3.5. Next, I will run Qwen3.5-27B as a same-generation check. Gemma 4, with 26B parameters, reaches 0.051.

**Slide 14 — Finding 4: robust to the language of the source text (1:00)**

23 of the 260 questions have French or German source text. I ran them again with an English translation of the passage only; the question, the instructions and the map stay the same.

None of the four models shows a significant difference. Sol, Claude and Qwen differ by less than 0.03. Gemini is somewhat better in English, by 0.059, but p = 0.13 and the confidence interval includes zero. So the models handle the original language well. The difficulty lies in reading the map, not the text.

**Slide 15 — Summary: three questions, three answers (1:15)**

To summarise in three questions.

- Can vision–language models ground historical events on historical maps? Partly: the best mean IoU is 0.48, the closed models reach 0.40 to 0.48, and the open models up to 0.20.
- Where is the difficulty? In drawing the exact extent. The closed models put the centre inside the gold region about 70 percent of the time, but fewer than half reach IoU 0.5.
- What affects performance? For open models, the difficulty level and the model size. The source language does not.

The contribution behind these answers is the benchmark: 260 questions on 81 historical maps, with difficulty levels, scale-aware evaluation and results for five models.

## Script: Part 4 — Next Steps (slide 16)

**Slide 16 — Next steps (1:30)**

My plan for December:

- First week: a failure analysis by error type, Qwen3.5-27B as a same-generation check for the size result, and Qwen with and without thinking.
- Second week: the full map plus zoomed patches on Qwen, with an oracle version that only gets the gold patch, and format sensitivity, for example coordinate order and the JSON format.
- From the 8th of December: I write the dataset and experiment chapters, and add the inter-annotator agreement from the second annotator.

There are two decisions I would like from you. First: is it OK that the main table keeps one identical prompt for all models, and per-model format tuning goes into a separate section? Second: the language result is on 23 items. Is a short section enough, or would you like it extended with a checked translation?

Thank you, I'm happy to take questions.

## Backup slides

Open a backup slide only when a question needs it; jump there and come back to the slide you were on.

| Slide | Open it when they ask | One line to say |
| --- | --- | --- |
| 18 Dataset by category | Years, regions or margin of error per category | "Same inclusion rule in every category; the margin per category is ±0.05–0.08, so I only interpret gaps above about 0.1." |
| 19 Full results | For hit@0.75, Boundary IoU, centre distance or confidence intervals | "Here are all metrics with bootstrap confidence intervals; the old-prompt numbers are below for reference." |
| 20 Non-VLM baseline | Whether a simpler, non-VLM method could do this | "An OCR baseline reads the printed text and matches place names: 0.013. Even the best OCR box per question reaches only 0.102, so the task cannot be solved by reading printed names." |
| 21 By category | Whether some event types are easier | "Differences between categories are mostly inside the ±0.05–0.08 margin, so I don't draw conclusions from them." |
| 22 Scale strata | Why 20 km and 200 km | "200 km sits in the largest natural gap between maps. 20 km is not clean, so I report 30 km as a robustness check." |
| 23 Run settings | Fairness of model settings | "Settings follow each API's defaults; Gemini's thinking cannot be switched off, so it uses the lowest level, LOW." |
| 24 Near-miss example | Another example of the extent problem | "Belfort: the models box the printed label, not the fortress symbol next to it, so the place is right but IoU is 0.12–0.15." |

## Likely questions

Not presented on the slides. These are prepared answers in case they come up.

| Question | Short answer |
| --- | --- |
| How do you know the gold answers are right? | Every one of the 260 questions was reviewed by hand, and 150 geometries were corrected. An independent second annotator (Jiakun) is labelling 60 items and redrawing 30, which will give an agreement score. |
| The closed models ran with the old prompt that had a "none" option. Is that fair? | They never used it: 0 of 260 for all three. So their results are equivalent to the final prompt. Qwen's 75 "none" items were rerun with the final prompt. |
| Isn't swapping Gemma's x and y cheating? | It was applied to every Gemma answer, not chosen per item, and a probe motivated it beforehand. I report both numbers, 0.032 and 0.051. Either way Gemma basically fails. |
| Are the model settings comparable? | Not fully. Reasoning and image resolution differ by API; Gemini's thinking cannot be disabled, so it uses LOW. The open models run at temperature 0 without thinking (backup slide 23). |
| How reliable is the line buffer? | It is derived from human tracing deviation on 9 lines so far. The second annotator's blind redraw adds 10 lines. Rankings are unchanged for half-widths up to 200 m. |
| Can a model answer from the map alone, without the text? | Not tested yet; it is a shortcut test that needs API budget. The review removed questions that were obviously answerable without the text. |
| Did you compare with a non-VLM baseline, e.g. OCR? | Yes (backup slide 20). Apple Vision OCR reads the printed text, and fixed rules match place names from the question and passage; the matched text box is the answer. Mean IoU 0.013 (hit@0.5 0.8%); by level 0.022 / 0.006 / 0.003. It finds a name in 210 of 260 questions, but almost never the answer, because the question does not name it. Even the best OCR box per question (uses the gold) reaches only 0.102. So the task cannot be solved by reading printed names. |
| Why is the dataset size 260, not a round number? | There was no target size: drafts with quality problems were removed, and 260 passed every rule. |
| Why is public health smaller? | Cholera reports rarely describe places that can be found on the map. I did not lower the standard to reach a quota. |
| Why does Sol score higher on level 3 than level 2? | Level 3 has the most line questions (25 of 76), and lines are easier for the closed models in this set. On area questions alone, Sol and Gemini show a weak decline (p ≈ 0.04). |
| Could the maps be in the training data? | The maps and sources are public domain, so yes, possibly. But the questions and gold geometries are new, and the models still miss more than half of the precise answers. |
| Is the size result just a newer model generation? | Partly possible: Qwen3.8 has no 9B / 2B, so the small models are Qwen3.5. A same-generation Qwen3.5-27B run is next. The 9B → 2B step (+0.029, p = 0.001) is within one generation. The 9B model often used Qwen's own box format; converted, it reaches 0.086, still far below 27B. |
| What about the multilingual analysis? | 23 of the 260 questions are French or German (16 + 7). I reran them with a machine-translated English text (Gemini, Sol, Claude, Qwen). No significant effect: Sol, Claude and Qwen differ by less than 0.03; Gemini −0.059, p = 0.13 in a strictly paired rerun. All CIs include 0 (slide 14). The translation was not checked by a human. |
| Why no fine-tuning or agent? | There is not enough time to fine-tune. The full map + zoomed patches experiment is the first step toward a tool-using pipeline: the model looks at a zoomed region before it answers. |
| Why does Qwen do so much worse than the closed models? | Even answering everything, it reaches 0.200. Its centre is inside the gold region only 36.5% of the time, so it often does not find the place. Model size is a large part of it (slide 13). The failure analysis in December will split this by error type. |
| Why does Gemma fail? | 0.051 even after the x/y fix. Hypothesis: the map is compressed into too few visual tokens to read small labels; the zoomed-patch experiment will test this. |

## Cue cards

| # | Say this |
| --- | --- |
| 1 | August–December: new benchmark, five models, December plan. |
| 2 | Motivation & task · benchmark · four findings · next steps. |
| 3 | Places in words, renamed or gone; period map is the only reference. Can a model mark it? |
| 4 | Others: modern / generated maps, questions, text answers. Ours: historical scans, historical narrative paragraph (verbatim; EN/FR/DE), region or line, IoU. First to do this (to our knowledge). |
| 5 | Map + passage + question → region or line (August: name → point). Oxford: gaol, St Thomas's, then New Hincksey. |
| 6 | 260 questions · 81 maps · 4 categories (98 / 56 / 57 / 49) · 1799–1919 · 154 / 31 / 75 · EN 237 / FR 16 / DE 7. |
| 7 | Text first: passage → question → AI draft → hand review; 150 / 260 geometries corrected. |
| 8 | 1 name printed (133) · 2 name converted (51) · 3 relation needed (76). Relation first, then name; an agent can apply it. |
| 9 | Mean IoU, hit@0.5, centre-in. Same prompt. Line buffer 100 m / 30 m / 1% = 1.5 × P90 tracing. |
| 10 | 0.480 · 0.449 · 0.396 · 0.200 · 0.051. All neighbours differ. |
| 11 | Centre-in ~71% vs IoU ≥ 0.5 ~48%: ~25-point gap. Gemini 0.64% ≈ 86 m. Peterloo: closed 0.82–0.89. |
| 12 | Qwen 0.25 → 0.17 → 0.13, p < 0.001; areas 0.27 → 0.18 → 0.08. Closed flat. |
| 13 | Qwen 27B 0.200 → 9B 0.054 → 2B 0.025, both steps p ≤ 0.001. Small = Qwen3.5. Next: Qwen3.5-27B. Gemma 0.051. |
| 14 | 23 FR/DE. 0 of 4 models significant. Gemini −0.059, p 0.13. The map is the hard part, not the text. |
| 15 | RQ1 partly, best 0.48 · RQ2 extent, not place · RQ3 difficulty + size matter, language not. |
| 16 | Wk 1 failure types, Qwen3.5-27B, thinking. Wk 2 patches + oracle, format. From 8 Dec writing + agreement. Ask: identical prompt OK? Language section length? |
