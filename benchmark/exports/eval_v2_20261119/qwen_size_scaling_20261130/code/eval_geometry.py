"""Unified region scoring for point / line / polygon event grounding.

Every gold and predicted geometry is converted to a pixel region on the
annotation image, then scored with IoU:

- polygon: filled interior (implicit closure)
- line:    polyline buffered by a half-width in ground metres (default 100 m),
           converted to pixels with the map's metres-per-pixel from
           --map-scales; without a scales file, the legacy half-width
           proportional to the image diagonal is used
- point:   disc with a radius proportional to the image diagonal

Because all types become regions, a single point dropped inside a large
gold polygon gets a low IoU instead of counting as a full hit. Point-in-region
and normalized centroid distance are reported as secondary diagnostics only.

Geometry format (same as atlas / review files):
    {"type": "point"|"line"|"polygon", "coordinates": [[x, y], ...]}
in native image pixels, top-left origin. ``None`` means "not on this map"
(gold) or abstention (prediction).

Usage:
    python benchmark/eval_geometry.py --gold gold.jsonl --pred predictions.json \
        --out scores.json
Gold JSONL rows need event_id, geometry, width, height (and image, to look up
the map scale). With --map-scales, line IoU is also reported over a sweep of
ground half-widths (LINE_SWEEP_M) and their mean, so results don't hinge on one
width.
Use --from-review ANNOTATIONS REVIEWS to build gold from the review round
(latest accepted / modified_accepted decision per event).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Provisional parameters: freeze before the main model runs.
LINE_HALF_WIDTH_FRAC = 0.01   # legacy: line buffer half-width = 1% of image diagonal
LINE_HALF_WIDTH_M = 100.0     # line buffer half-width in ground metres (needs map scale)
LINE_SWEEP_M = (25, 50, 100, 200, 400)
POINT_RADIUS_FRAC = 0.02      # point disc radius = 2% of image diagonal
IOU_THRESHOLDS = (0.5, 0.75)
BOUNDARY_DILATION_FRAC = 0.02  # Boundary IoU band width = 2% of image diagonal (Cheng et al. 2021)
GEOMETRY_TYPES = ("point", "line", "polygon")


def _parse(value):
    """Accept dicts or the stringified dicts found in some review files."""
    if value is None or value == "None" or value == "":
        return None
    if isinstance(value, str):
        import ast
        value = ast.literal_eval(value)
    return value


def validate(geom):
    """Return a normalised geometry or raise ValueError."""
    geom = _parse(geom)
    if geom is None:
        return None
    gtype = geom.get("type")
    if gtype not in GEOMETRY_TYPES:
        raise ValueError(f"unknown geometry type: {gtype!r}")
    coords = geom.get("coordinates")
    if not isinstance(coords, list) or not coords:
        raise ValueError("coordinates must be a non-empty list")
    if gtype == "point" and isinstance(coords[0], (int, float)):
        raise ValueError("point must be [[x, y]], got [x, y]")
    pts = []
    for p in coords:
        if not (isinstance(p, (list, tuple)) and len(p) == 2):
            raise ValueError(f"bad vertex: {p!r}")
        x, y = float(p[0]), float(p[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError("non-finite coordinate")
        pts.append((x, y))
    minimum = {"point": 1, "line": 2, "polygon": 3}[gtype]
    if len(pts) < minimum:
        raise ValueError(f"{gtype} needs at least {minimum} vertices")
    if gtype == "point" and len(pts) != 1:
        raise ValueError("point must have exactly one vertex")
    return {"type": gtype, "coordinates": pts}


def diagonal(width, height):
    return math.hypot(width, height)


def to_mask(geom, width, height, line_half_width_frac=LINE_HALF_WIDTH_FRAC,
            point_radius_frac=POINT_RADIUS_FRAC, line_half_width_px=None):
    """Rasterize a validated geometry into a boolean mask (height x width).

    ``line_half_width_px`` overrides the diagonal-based line half-width.
    """
    img = Image.new("1", (width, height), 0)
    if geom is None:
        return np.zeros((height, width), dtype=bool)
    draw = ImageDraw.Draw(img)
    pts = geom["coordinates"]
    diag = diagonal(width, height)
    if geom["type"] == "polygon":
        draw.polygon(pts, fill=1, outline=1)
    elif geom["type"] == "line":
        r = max(1.0, line_half_width_px if line_half_width_px is not None
                else line_half_width_frac * diag)
        draw.line(pts, fill=1, width=max(1, int(round(2 * r))))
        for x, y in pts:  # round joins and caps
            draw.ellipse([x - r, y - r, x + r, y + r], fill=1)
    else:
        r = max(1.0, point_radius_frac * diag)
        x, y = pts[0]
        draw.ellipse([x - r, y - r, x + r, y + r], fill=1)
    return np.array(img, dtype=bool)


def centroid(geom):
    xs = [p[0] for p in geom["coordinates"]]
    ys = [p[1] for p in geom["coordinates"]]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def _erode_square(mask, r):
    """Binary erosion by a (2r+1)x(2r+1) square, outside the image counts as 0.

    Same as cv2.erode with a 3x3 kernel iterated r times on a zero-padded mask,
    which is what the reference Boundary IoU code does.
    """
    if r <= 0:
        return mask.copy()
    k = 2 * r + 1

    def along(a, axis):
        a = np.moveaxis(a, axis, 0)
        pad = np.pad(a.astype(np.int32), [(r + 1, r)] + [(0, 0)] * (a.ndim - 1))
        c = np.cumsum(pad, axis=0)
        win = c[k:] - c[:-k]
        return np.moveaxis(win == k, 0, axis)

    return along(along(mask, 0), 1)


def boundary_band(mask, r):
    """Pixels of ``mask`` within r pixels of its contour (inner boundary band)."""
    return mask & ~_erode_square(mask, r)


def boundary_iou(g, p, width, height, dilation_frac=BOUNDARY_DILATION_FRAC):
    """Boundary IoU (Cheng et al., CVPR 2021) between two masks."""
    r = max(1, int(round(dilation_frac * diagonal(width, height))))
    return _iou(boundary_band(g, r), boundary_band(p, r))


def _iou(a, b):
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / union) if union else 0.0


def score_event(gold, pred, width, height, pred_error=None, metres_per_px=None,
                line_half_width_m=None, line_rule_px=None, line_rule=None, **params):
    """Score one event. ``gold``/``pred`` are raw geometries (or None).

    Returns a dict with outcome, iou, hits and diagnostics.
    outcome is one of: scored, correct_abstention, false_abstention,
    false_presence, invalid_prediction.

    With ``metres_per_px`` and ``line_half_width_m``, line buffers are set in
    ground metres and ``iou_sweep`` holds the IoU at each LINE_SWEEP_M width.
    """
    gold = validate(gold)
    out = {"gold_type": gold["type"] if gold else None, "pred_type": None,
           "iou": 0.0, "point_in_region": None, "centroid_dist_norm": None}
    if gold and gold["type"] == "line":
        out["has_scale"] = bool(metres_per_px)
    if pred_error is not None:
        out.update(outcome="invalid_prediction", error=str(pred_error))
        return _hits(out)
    try:
        pred = validate(pred)
    except (ValueError, SyntaxError, TypeError) as exc:
        out.update(outcome="invalid_prediction", error=str(exc))
        return _hits(out)
    out["pred_type"] = pred["type"] if pred else None
    if gold is None:
        out["outcome"] = "correct_abstention" if pred is None else "false_presence"
        out["iou"] = 1.0 if pred is None else 0.0
        return _hits(out)
    if pred is None:
        out["outcome"] = "false_abstention"
        return _hits(out)
    if gold["type"] == "line" and line_rule_px is not None:
        # per-map rule (see attach_line_rules): overrides the global width
        params = dict(params, line_half_width_px=line_rule_px)
        out["line_half_width_px"] = line_rule_px
        out["line_rule"] = line_rule
        line_half_width_m = None
    metric = gold["type"] == "line" and line_half_width_m is not None
    if metric:
        if not metres_per_px:
            raise ValueError("line gold needs metres_per_px when widths are in metres")
        params = dict(params, line_half_width_px=line_half_width_m / metres_per_px)
        out["line_half_width_px"] = params["line_half_width_px"]
    g = to_mask(gold, width, height, **params)
    p = to_mask(pred, width, height, **params)
    out["iou"] = _iou(g, p)
    if gold["type"] == "polygon":
        # area answers only: a buffered line has no meaningful contour of its own
        out["boundary_iou"] = boundary_iou(g, p, width, height)
    if gold["type"] == "line" and metres_per_px and (metric or line_rule_px is not None):
        out["iou_sweep"] = {}
        for m in LINE_SWEEP_M:
            sp = dict(params, line_half_width_px=m / metres_per_px)
            out["iou_sweep"][str(m)] = _iou(to_mask(gold, width, height, **sp),
                                            to_mask(pred, width, height, **sp))
    cx, cy = centroid(pred)
    ix, iy = int(round(cx)), int(round(cy))
    out["point_in_region"] = bool(0 <= ix < width and 0 <= iy < height and g[iy, ix])
    gx, gy = centroid(gold)
    out["centroid_dist_norm"] = math.hypot(cx - gx, cy - gy) / diagonal(width, height)
    out["type_match"] = pred["type"] == gold["type"]
    out["outcome"] = "scored"
    return _hits(out)


def _hits(out):
    for t in IOU_THRESHOLDS:
        out[f"hit@{t}"] = out["iou"] >= t
    return out


def aggregate(rows):
    """Summaries overall and per gold type. Every event counts; failures score 0."""
    groups = defaultdict(list)
    for r in rows:
        groups["all"].append(r)
        groups[r["gold_type"] or "outside_map"].append(r)
    summary = {}
    for name, items in groups.items():
        n = len(items)
        s = {"n": n,
             "mean_iou": sum(r["iou"] for r in items) / n,
             "outcomes": dict(sorted(_count(r["outcome"] for r in items).items()))}
        for t in IOU_THRESHOLDS:
            s[f"hit@{t}"] = sum(r[f"hit@{t}"] for r in items) / n
        if name == "line" and any("iou_sweep" in r for r in items):
            # over line items whose map has a scale; failures count as 0 at every width, like mean_iou
            sc = [r for r in items if r.get("has_scale")]
            sweep = {str(m): sum(r.get("iou_sweep", {}).get(str(m), 0.0) for r in sc) / len(sc)
                     for m in LINE_SWEEP_M}
            s["n_sweep"] = len(sc)
            s["mean_iou_sweep_m"] = sweep
            s["mean_iou_sweep_avg"] = sum(sweep.values()) / len(sweep)
        if name in ("all", "polygon"):
            poly = [r for r in items if r["gold_type"] == "polygon"]
            if poly:  # failures count as 0, like mean_iou
                s["mean_boundary_iou_polygon"] = sum(r.get("boundary_iou", 0.0) for r in poly) / len(poly)
                s["n_polygon"] = len(poly)
        scored = [r for r in items if r["outcome"] == "scored"]
        if scored:
            s["type_match_rate"] = sum(r["type_match"] for r in scored) / len(scored)
            s["point_in_region_rate"] = sum(r["point_in_region"] for r in scored) / len(scored)
            d = sorted(r["centroid_dist_norm"] for r in scored)
            s["median_centroid_dist_norm"] = d[len(d) // 2] if len(d) % 2 else (d[len(d) // 2 - 1] + d[len(d) // 2]) / 2
        summary[name] = s
    return summary


def _count(values):
    c = defaultdict(int)
    for v in values:
        c[v] += 1
    return c


# ---------------------------------------------------------------- loading

def load_map_scales(path):
    """CSV with columns image, metres_per_px -> {image path: metres per pixel}."""
    import csv
    with open(path, encoding="utf-8", newline="") as f:
        return {row["image"]: float(row["metres_per_px"])
                for row in csv.DictReader(f) if row.get("metres_per_px")}


def attach_scales(gold, scales):
    """Set metres_per_px on each gold row from its image (full path or file name).

    Raises if a line item's map has no scale: there is no silent diagonal fallback.
    """
    by_name = {Path(k).name: v for k, v in scales.items()}
    missing = set()
    for row in gold.values():
        image = row.get("image") or ""
        mpp = scales.get(image, by_name.get(Path(image).name))
        if mpp:
            row["metres_per_px"] = mpp
        elif row.get("geometry") and _parse(row["geometry"]).get("type") == "line":
            missing.add(image or row["event_id"])
    if missing:
        raise ValueError(f"no map scale for line items on: {sorted(missing)}")
    return gold


def load_gold_jsonl(path):
    gold = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            gold[row["event_id"]] = row
    return gold


def candidate_digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load_review_gold(annotations_path, reviews_path,
                     accepted=("accepted", "modified_accepted", "accepted_no_location")):
    """Gold = latest review per event whose decision is accepted.

    Uses the reviewer's human_geometry when present, else the candidate geometry.
    "accepted_no_location" is a reviewer-confirmed abstention item: gold is None ("not on this map").
    A review whose candidate_sha256 no longer matches the candidate (text or geometry changed since) is stale and skipped,
    using the same digest as serve_reviews.py.
    """
    cands = {r["event_id"]: r for r in map(json.loads, _lines(annotations_path))}
    latest = {}
    for r in map(json.loads, _lines(reviews_path)):
        latest[r["event_id"]] = r
    gold = {}
    for eid, rev in latest.items():
        if rev.get("decision") not in accepted or eid not in cands:
            continue
        cand = cands[eid]
        if rev.get("candidate_sha256") and rev["candidate_sha256"] != candidate_digest(cand):
            continue
        image = _parse(rev.get("annotation_image") or cand.get("annotation_image"))
        geom = _parse(rev.get("human_geometry")) or _parse(cand.get("geometry"))
        if rev.get("decision") == "accepted_no_location" or (cand.get("status") == "outside_map" and not rev.get("human_geometry")):
            geom = None
        gold[eid] = {"event_id": eid, "geometry": geom, "image": image.get("path"),
                     "width": int(image["width"]), "height": int(image["height"])}
    return gold


def load_predictions(path):
    """Accept {"predictions": [...]}, a list, or JSONL. Rows: event_id, geometry, [error]."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
        rows = data["predictions"] if isinstance(data, dict) else data
    except json.JSONDecodeError:
        rows = [json.loads(l) for l in text.splitlines() if l.strip()]
    return {r["event_id"]: r for r in rows}


def _lines(path):
    return [l for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def load_line_rules(path):
    """CSV image, metres_per_px, line_half_width_m, line_half_width_diag_frac -> {image: row}.

    Each line-bearing map gets exactly one rule: a ground half-width in metres (needs
    metres_per_px) or a fraction of the image diagonal (maps without a usable scale).
    """
    import csv
    with open(path, encoding="utf-8", newline="") as f:
        return {row["image"]: row for row in csv.DictReader(f)}


def attach_line_rules(gold, rules):
    """Set line_rule_px (and metres_per_px when known) on each gold row; raise if a line item has no rule."""
    by_name = {Path(k).name: v for k, v in rules.items()}
    missing = set()
    for row in gold.values():
        image = row.get("image") or ""
        rule = rules.get(image, by_name.get(Path(image).name))
        if rule and rule.get("metres_per_px"):
            row["metres_per_px"] = float(rule["metres_per_px"])
        is_line = bool(row.get("geometry")) and _parse(row["geometry"]).get("type") == "line"
        if not is_line:
            continue
        if rule and rule.get("line_half_width_diag_frac"):
            frac = float(rule["line_half_width_diag_frac"])
            row["line_rule_px"] = frac * diagonal(row["width"], row["height"])
            row["line_rule"] = f"{frac:g} x diagonal"
        elif rule and rule.get("line_half_width_m") and rule.get("metres_per_px"):
            m = float(rule["line_half_width_m"])
            row["line_rule_px"] = m / float(rule["metres_per_px"])
            row["line_rule"] = f"{m:g} m"
        else:
            missing.add(image or row["event_id"])
    if missing:
        raise ValueError(f"no line rule for line items on: {sorted(missing)}")
    return gold


def evaluate(gold, preds, **params):
    line_rules = params.pop("line_rules", None)
    rows = []
    for eid in sorted(gold):
        g = gold[eid]
        p = preds.get(eid)
        scale = {"metres_per_px": g.get("metres_per_px"),
                 "line_rule_px": g.get("line_rule_px"), "line_rule": g.get("line_rule")}
        if p is None:
            r = score_event(g["geometry"], None, g["width"], g["height"],
                            pred_error="missing prediction", **scale, **params)
        else:
            r = score_event(g["geometry"], p.get("geometry"), g["width"], g["height"],
                            pred_error=p.get("error"), **scale, **params)
        r["event_id"] = eid
        rows.append(r)
    metric = params.get("line_half_width_m") is not None or line_rules is not None
    return {"parameters": {"line_rules": line_rules,
                           "line_half_width_m": params.get("line_half_width_m"),
                           "line_sweep_m": list(LINE_SWEEP_M) if metric else None,
                           "line_half_width_frac": None if metric else params.get("line_half_width_frac", LINE_HALF_WIDTH_FRAC),
                           "point_radius_frac": params.get("point_radius_frac", POINT_RADIUS_FRAC),
                           "iou_thresholds": list(IOU_THRESHOLDS),
                           "boundary_dilation_frac": BOUNDARY_DILATION_FRAC},
            "summary": aggregate(rows), "events": rows,
            "unscored_predictions": sorted(set(preds) - set(gold))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--gold", help="gold JSONL with event_id, geometry, width, height")
    src.add_argument("--from-review", nargs=2, metavar=("ANNOTATIONS", "REVIEWS"))
    ap.add_argument("--pred", required=True)
    ap.add_argument("--out")
    ap.add_argument("--map-scales", help="CSV image,metres_per_px; line widths then in ground metres")
    ap.add_argument("--line-rules", help="CSV with a per-map line rule (metres or diagonal fraction); overrides --map-scales")
    ap.add_argument("--line-half-width-m", type=float, default=LINE_HALF_WIDTH_M)
    ap.add_argument("--line-half-width-frac", type=float, default=LINE_HALF_WIDTH_FRAC,
                    help="legacy width, used only without --map-scales")
    ap.add_argument("--point-radius-frac", type=float, default=POINT_RADIUS_FRAC)
    a = ap.parse_args(argv)
    gold = load_gold_jsonl(a.gold) if a.gold else load_review_gold(*a.from_review)
    params = {"point_radius_frac": a.point_radius_frac}
    if a.line_rules:
        attach_line_rules(gold, load_line_rules(a.line_rules))
        params["line_rules"] = a.line_rules
    elif a.map_scales:
        attach_scales(gold, load_map_scales(a.map_scales))
        params["line_half_width_m"] = a.line_half_width_m
    else:
        params["line_half_width_frac"] = a.line_half_width_frac
    result = evaluate(gold, load_predictions(a.pred), **params)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
