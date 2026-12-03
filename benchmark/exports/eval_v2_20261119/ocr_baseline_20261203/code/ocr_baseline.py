#!/usr/bin/env python3
"""OCR baseline for the final 260 questions (2026-12-03): no learning, no LLM, no API.

Run from benchmark/exports/eval_v2_20261119 with the hegrounding .venv python:
    ../../../.venv/bin/python ocr_baseline_20261203/code/ocr_baseline.py

Input: ocr_baseline_20261203/ocr_cache/<image stem>.json from code/vision_ocr (Apple Vision, accurate, en/fr/de,
no language correction, 1536 px tiles with 256 px overlap above 2000 px).

Fixed rule (all parameters below, chosen before scoring and never tuned on the gold):
 1. OCR clean-up: drop empty / one-character texts; merge duplicates from overlapping tiles (same normalised text and
    box IoU >= 0.5 -> keep the higher confidence).
 2. Candidate place names: maximal runs of capitalised words (connectors de/du/des/la/le/les/of/the/von/der/am/an/
    sur/en/St. allowed inside a run), from the question first and then from the passage, in order of appearance.
    A run's leading stopwords (question words, articles, "Mark", months ...) are stripped; candidates shorter than
    3 normalised characters are dropped. Runs never cross sentence punctuation (. ; : ! ?), except after "St.";
    trailing stopwords are stripped too. A sentence-initial first word is dropped when the same word also occurs in
    lower case in the text (e.g. "Cases" at a sentence start), since it is then an ordinary word, not a name.
 3. Normalisation: Unicode NFKD, accents removed, lower case, only letters/digits/space, spaces collapsed.
 4. Similarity of a candidate c to an OCR text o: 1.0 if equal; 0.9 if c occurs in o as whole words; otherwise
    difflib.SequenceMatcher ratio(c, o), only for candidates of >= 5 characters. A match needs similarity >= 0.80.
 (Rules 2 and 4 were corrected once on 2026-12-03 after reading the candidate lists of four items, which showed
  tokenisation bugs: runs crossing sentence ends, and 3-letter fuzzy matches. The 0.80 threshold was never changed.)
 5. Choice: if any question candidate matches, take the best (similarity, then earliest candidate, then higher OCR
    confidence) among question candidates; otherwise the same among passage candidates; otherwise no match.
 6. Prediction: the matched OCR text box as {"type": "box"} in 0-1000 relative coordinates (same format as the models).
    No match: main result answers {"type": "none"} (scores 0); a second variant answers a centre box of 10% x 10%.
Scoring: unchanged code/convert_predictions.py and code/eval_geometry.py with gold/gold_polygon.jsonl and
line_rules.csv; metrics as score_size_scaling.py (mean IoU, hit@0.5, centre-in, by difficulty level, by gold type).
"""
import csv
import difflib
import importlib.util
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import numpy as np

O = Path("ocr_baseline_20261203")
TASKS = Path("final260_main_20261129/tasks.jsonl")
IDS = Path("qwen_size_scaling_20261130/pkg/ids.txt")
LEVELS = Path("../../diagnostics/difficulty_cue_20261126/item_levels.csv")
THRESH = 0.80
MIN_LEN = 3
CENTRE_FRAC = 0.10
CONNECT = {"de", "du", "des", "la", "le", "les", "of", "the", "von", "der", "am", "an", "sur", "en", "st", "st."}
STOP = set("""which where what who whom whose when why how mark the a an in on at to of and or but this that these those
it its is was were be been are from by with for as near between into onto upon over under about after before during
general colonel captain major lieutenant sir mr mrs dr monsieur m january february march april may june july august
september october november december monday tuesday wednesday thursday friday saturday sunday i we they he she you
there then thus here also however indeed one two three four five six seven eight nine ten first second third""".split())

spec = importlib.util.spec_from_file_location("ss", "qwen_size_scaling_20261130/code/score_size_scaling.py")
ss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ss)


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


WORD = r"(?:St\.|[A-ZÀ-ÖØ-Þ][\w'’\-]*)"
RUN = re.compile(rf"{WORD}(?:[ \t]+(?:(?:de|du|des|la|le|les|of|the|von|der|am|an|sur|en)[ \t]+)*{WORD})*")
SENT_END = re.compile(r"[.;:!?]\s*$")


def candidates(text):
    text = text or ""
    lower_words = set(re.findall(r"\b[a-zà-ÿ][\w'’\-]*", text))
    out = []
    for m in RUN.finditer(text):
        words = m.group(0).split()
        before = text[:m.start()]
        sentence_start = (before.strip() == "") or bool(SENT_END.search(before)) or before.rstrip().endswith(('"', '“'))
        if words and sentence_start and words[0] != "St." and words[0].lower() in lower_words:
            words = words[1:]
        while words and (norm(words[0]) in STOP or norm(words[0]) in CONNECT - {"st", "st."}):
            words = words[1:]
        while words and (norm(words[-1]) in STOP or norm(words[-1]) in CONNECT - {"st", "st."}):
            words = words[:-1]
        c = norm(" ".join(words))
        if len(c.replace(" ", "")) >= MIN_LEN and c not in STOP and c not in out:
            out.append(c)
    return out


def box_iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def load_ocr(stem):
    d = json.load(open(O / "ocr_cache" / f"{stem}.json"))
    obs = [o for o in d["observations"] if len(norm(o["text"]).replace(" ", "")) >= 2]
    obs.sort(key=lambda o: -o["conf"])
    kept = []
    for o in obs:
        n = norm(o["text"])
        if any(norm(k["text"]) == n and box_iou(k["bbox"], o["bbox"]) >= 0.5 for k in kept):
            continue
        kept.append(o)
    for k in kept:
        k["norm"] = norm(k["text"])
    return kept


def sim(c, o):
    if c == o:
        return 1.0
    if re.search(rf"(?:^| ){re.escape(c)}(?: |$)", o):
        return 0.9
    if len(c.replace(" ", "")) < 5:
        return 0.0
    return difflib.SequenceMatcher(None, c, o).ratio()


def best_match(cands, ocr):
    best = None
    for ci, c in enumerate(cands):
        for o in ocr:
            s = sim(c, o["norm"])
            if s >= THRESH:
                key = (s, -ci, o["conf"])
                if best is None or key > best[0]:
                    best = (key, c, o)
    return best


def main():
    ids = IDS.read_text().split()
    tasks = {t["event_id"]: t for t in map(json.loads, open(TASKS, encoding="utf-8")) if t}
    level = {r["event_id"]: int(r["level"]) for r in csv.DictReader(open(LEVELS, encoding="utf-8"))}
    cache = {}
    rows_none, rows_centre, log = [], [], []
    for e in ids:
        t = tasks[e]
        stem = Path(t["image"]).stem
        if stem not in cache:
            cache[stem] = load_ocr(stem)
        ocr = cache[stem]
        qc, pc = candidates(t["question"]), candidates(t["model_input_text"])
        m, src = best_match(qc, ocr), "question"
        if m is None:
            m, src = best_match(pc, ocr), "passage"
        W, H = t["width"], t["height"]
        if m:
            x1, y1, x2, y2 = m[2]["bbox"]
            b = [round(x1 / W * 1000, 2), round(y1 / H * 1000, 2), round(x2 / W * 1000, 2), round(y2 / H * 1000, 2)]
            raw = json.dumps({"type": "box", "bbox": b})
            rows_none.append({"event_id": e, "model": "ocr-baseline", "raw": raw})
            rows_centre.append({"event_id": e, "model": "ocr-baseline-centre", "raw": raw})
            log.append({"event_id": e, "level": level[e], "matched_from": src, "candidate": m[1], "ocr_text": m[2]["text"],
                        "similarity": round(m[0][0], 3), "ocr_conf": round(m[2]["conf"], 3), "bbox_px": [round(v, 1) for v in m[2]["bbox"]],
                        "question_candidates": qc, "passage_candidates": pc[:30]})
        else:
            h = CENTRE_FRAC * 1000 / 2
            rows_none.append({"event_id": e, "model": "ocr-baseline", "raw": json.dumps({"type": "none"})})
            rows_centre.append({"event_id": e, "model": "ocr-baseline-centre",
                                "raw": json.dumps({"type": "box", "bbox": [500 - h, 500 - h, 500 + h, 500 + h]})})
            log.append({"event_id": e, "level": level[e], "matched_from": None, "question_candidates": qc, "passage_candidates": pc[:30]})
    (O / "runs").mkdir(exist_ok=True); (O / "scores").mkdir(exist_ok=True)
    res = {"rule": {"threshold": THRESH, "min_len": MIN_LEN, "centre_frac": CENTRE_FRAC}, "n": len(ids),
           "matched": sum(1 for r in log if r["matched_from"]),
           "matched_from_question": sum(1 for r in log if r["matched_from"] == "question"),
           "matched_from_passage": sum(1 for r in log if r["matched_from"] == "passage"),
           "matched_by_level": {l: sum(1 for r in log if r["matched_from"] and r["level"] == l) for l in (1, 2, 3)},
           "ocr_observations_after_dedup": sum(len(v) for v in cache.values()), "variants": {}}
    for name, rows in (("ocr-baseline", rows_none), ("ocr-baseline-centre", rows_centre)):
        raw = O / f"runs/{name}.raw.jsonl"
        raw.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        pred = O / f"scores/{name}.pred.json"
        subprocess.run([sys.executable, "code/convert_predictions.py", "--raw", str(raw), "--tasks", str(TASKS), "--out", str(pred)],
                       check=True, stdout=subprocess.DEVNULL)
        ev = ss.run_eval(pred, O / f"scores/{name}.score_polygon.json")
        res["variants"][name] = ss.metrics(ev, ids, level)
    # the five main-table models, same metric function
    res["models"] = {}
    for m in ("gemini-4-neon-low", "gpt-6.2-sol", "claude-opus-5-5", "qwen3.8-27b-4bit", "gemma-4-26b-q4"):
        ev = {x["event_id"]: x for x in json.load(open(f"final260_main_20261129/runs/{m}.score_polygon.json"))["events"]}
        res["models"][m] = ss.metrics(ev, ids, level, ci=False)
    (O / "scores/match_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (O / "scores/results_ocr_baseline_20261203.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    v = res["variants"]["ocr-baseline"]
    print(json.dumps({k: res[k] for k in ("matched", "matched_from_question", "matched_from_passage", "matched_by_level")}))
    for k in ("all", "level1", "level2", "level3", "polygon", "line"):
        print(k, {x: v[k][x] for x in ("n", "mean_iou", "hit@0.5", "center_in")})


if __name__ == "__main__":
    main()
