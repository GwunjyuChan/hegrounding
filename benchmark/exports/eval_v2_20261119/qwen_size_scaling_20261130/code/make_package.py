#!/usr/bin/env python3
"""Build the 2026-11-30 Qwen size-scaling package: all final 260 items with the final prompt
grounding-v2-nonone-20261128 (prompt.user_prompt_v2_nonone), i.e. final260_20261126/tasks.jsonl with the
none answer line removed. For the 75 items in rerun_nonone_20261128 the new prompt is asserted to be
byte-identical to the one Qwen3.8-27B answered in the main table. Run from eval_v2_20261119/:

    python3 qwen_size_scaling_20261130/code/make_package.py
"""
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "code")
import prompt  # noqa: E402

out_dir = Path("qwen_size_scaling_20261130/pkg")
out_dir.mkdir(parents=True, exist_ok=True)
if not (out_dir / "images").exists():
    os.symlink("../../images", out_dir / "images")

rerun = {json.loads(l)["event_id"]: json.loads(l) for l in open("rerun_nonone_20261128/tasks.jsonl", encoding="utf-8")}
rows = []
for line in open("final260_20261126/tasks.jsonl", encoding="utf-8"):
    t = json.loads(line)
    assert t["user_prompt"] == prompt.user_prompt_v2(t["model_input_text"], t["question"])
    new = prompt.user_prompt_v2_nonone(t["model_input_text"], t["question"])
    assert t["user_prompt"].count(prompt.NONE_LINE_V2) == 1 and t["user_prompt"].replace(prompt.NONE_LINE_V2, "") == new
    r = dict(t, user_prompt=new, prompt_version=prompt.PROMPT_VERSION_V2_NONONE)
    if t["event_id"] in rerun:
        assert rerun[t["event_id"]] == r, t["event_id"]
    rows.append(r)
assert len(rows) == 260 and len({r["event_id"] for r in rows}) == 260
assert sum(r["event_id"] in rerun for r in rows) == 75
text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
(out_dir / "tasks.jsonl").write_text(text, encoding="utf-8")
(out_dir / "ids.txt").write_text("".join(r["event_id"] + "\n" for r in rows))
cat = hashlib.sha256("".join(r["system_prompt"] + "\x00" + r["user_prompt"] + "\x00" for r in rows).encode()).hexdigest()
print("260 items; tasks.jsonl sha256", hashlib.sha256(text.encode()).hexdigest(), "; prompts concat sha256", cat)
