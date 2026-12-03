#!/usr/bin/env python3
"""Run one vision model over tasks.jsonl through an OpenAI-compatible Chat Completions API.

Works for GPT-5 (OpenAI) and for Qwen-VL through any OpenAI-compatible endpoint
(Alibaba DashScope/Model Studio, vLLM, LM Studio, ...). One independent call per
task; raw replies are appended to --out, so an interrupted run resumes where it
stopped. Parse the replies afterwards with convert_predictions.py.

Examples (run from the package folder):
    export OPENAI_API_KEY=...
    python3 code/run_models.py --model gpt-5 --out runs/gpt-5.raw.jsonl

    export DASHSCOPE_API_KEY=...
    python3 code/run_models.py --model qwen3-vl-plus \
        --base-url https://dashscope-intl.aliyuncs.com/compatible-mode/v1 \
        --api-key-env DASHSCOPE_API_KEY --out runs/qwen3-vl-plus.raw.jsonl

Add --limit 2 for a cheap trial, --dry-run to print the first request without calling anything.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

# JSON Schema of the three allowed answers (prompt grounding-v1/v2). Sent only with --json-schema,
# for servers that support constrained decoding (e.g. llama.cpp's OpenAI endpoint).
_COORD = {"type": "integer", "minimum": 0, "maximum": 1000}
ANSWER_SCHEMA = {"anyOf": [
    {"type": "object", "properties": {"type": {"const": "box"},
                                      "bbox": {"type": "array", "items": _COORD, "minItems": 4, "maxItems": 4}},
     "required": ["type", "bbox"], "additionalProperties": False},
    {"type": "object", "properties": {"type": {"const": "line"},
                                      "points": {"type": "array", "minItems": 2,
                                                 "items": {"type": "array", "items": _COORD, "minItems": 2, "maxItems": 2}}},
     "required": ["type", "points"], "additionalProperties": False},
    {"type": "object", "properties": {"type": {"const": "none"}}, "required": ["type"], "additionalProperties": False},
]}

MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def image_url(path, max_pixels=None):
    path = Path(path)
    if max_pixels:
        from PIL import Image
        with Image.open(path) as im:
            if im.width * im.height > max_pixels:
                s = (max_pixels / (im.width * im.height)) ** 0.5
                im = im.convert("RGB").resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "PNG")
                return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    data = path.read_bytes()
    mime = MIME.get(path.suffix.lower())
    if mime is None:  # e.g. GIF: re-encode losslessly as PNG, same pixels and size
        from PIL import Image
        buf = io.BytesIO()
        with Image.open(path) as im:
            im.convert("RGB").save(buf, "PNG")
        data, mime = buf.getvalue(), "image/png"
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def build_messages(task, package, detail, max_pixels=None):
    image = {"url": image_url(package / task["image"], max_pixels)}
    if detail:
        image["detail"] = detail
    return [
        {"role": "system", "content": task["system_prompt"]},
        {"role": "user", "content": [
            {"type": "image_url", "image_url": image},
            {"type": "text", "text": task["user_prompt"]},
        ]},
    ]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--package", default=".", help="package folder holding tasks.jsonl and images/")
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True, help="raw replies, JSONL (appended; resumes)")
    ap.add_argument("--base-url", default=None, help="OpenAI-compatible endpoint; default OpenAI")
    ap.add_argument("--api-key-env", default="OPENAI_API_KEY")
    ap.add_argument("--max-tokens", type=int, default=None,
                    help="output token cap (sent as max_completion_tokens to OpenAI, max_tokens elsewhere)")
    ap.add_argument("--temperature", type=float, default=None, help="sampling temperature; omitted unless set")
    ap.add_argument("--reasoning-effort", default=None, help="GPT-5 only: minimal|low|medium|high")
    ap.add_argument("--detail", default="high", help="OpenAI image detail; '' to omit")
    ap.add_argument("--ids", nargs="*", help="only these event_ids")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--max-pixels", type=int, default=None,
                    help="downscale larger images to this many pixels before sending (recorded per row)")
    ap.add_argument("--json-schema", action="store_true",
                    help="constrain the reply to ANSWER_SCHEMA via response_format (server must support it)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    package = Path(a.package)
    tasks = [json.loads(l) for l in (package / "tasks.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.ids:
        tasks = [t for t in tasks if t["event_id"] in set(a.ids)]
    out = Path(a.out)
    done = set()
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                if r.get("error") is None:
                    done.add(r["event_id"])
    todo = [t for t in tasks if t["event_id"] not in done][: a.limit]
    openai_host = a.base_url is None or "api.openai.com" in a.base_url

    if a.dry_run:
        msgs = build_messages(todo[0], package, a.detail if openai_host else "")
        msgs[1]["content"][0]["image_url"]["url"] = msgs[1]["content"][0]["image_url"]["url"][:60] + "..."
        print(json.dumps({"model": a.model, "messages": msgs}, indent=2, ensure_ascii=False))
        print(f"{len(todo)} tasks to run, {len(done)} already done")
        return

    from openai import OpenAI
    client = OpenAI(api_key=os.environ[a.api_key_env], base_url=a.base_url)
    out.parent.mkdir(parents=True, exist_ok=True)
    for i, task in enumerate(todo, 1):
        kwargs = {"model": a.model, "messages": build_messages(task, package, a.detail if openai_host else "", a.max_pixels)}
        if a.max_tokens:
            kwargs["max_completion_tokens" if openai_host else "max_tokens"] = a.max_tokens
        if a.reasoning_effort:
            kwargs["reasoning_effort"] = a.reasoning_effort
        if a.temperature is not None:
            kwargs["temperature"] = a.temperature
        if a.json_schema:
            kwargs["response_format"] = {"type": "json_schema",
                                         "json_schema": {"name": "map_answer", "schema": ANSWER_SCHEMA}}
        row = {"event_id": task["event_id"], "model": a.model, "base_url": a.base_url or "https://api.openai.com/v1",
               "prompt_version": task["prompt_version"], "image_sha256": task["image_sha256"],
               "request_params": {k: v for k, v in kwargs.items() if k != "messages"},
               "image_max_pixels": a.max_pixels if a.max_pixels and task["width"] * task["height"] > a.max_pixels else None}
        for attempt in range(1, a.retries + 1):
            t0 = time.time()
            try:
                resp = client.chat.completions.create(**kwargs)
                choice = resp.choices[0]
                row.update(raw=choice.message.content, finish_reason=choice.finish_reason,
                           response_id=resp.id, served_model=resp.model,
                           usage=resp.usage.model_dump() if resp.usage else None, error=None)
                break
            except Exception as e:  # keep going; failed rows are retried on the next run
                row.update(raw=None, error=f"{type(e).__name__}: {e}")
                if attempt < a.retries:
                    time.sleep(2 ** attempt)
        row["latency_s"] = round(time.time() - t0, 2)
        row["time_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        status = "ERROR " + row["error"][:80] if row["error"] else (row["raw"] or "")[:80].replace("\n", " ")
        print(f"[{i}/{len(todo)}] {task['event_id']}: {status}", flush=True)


if __name__ == "__main__":
    main()
