#!/bin/zsh
# usage: run.sh <tag> <model_dir> <out_raw> [run_models args...]
set -u
TAG=$1; MODEL=$2; OUT=$3; shift 3
W=~/qwen_size_scaling_20261130
cd /Users/lukaka/agent-workspace/projects/hegrounding/benchmark/exports/eval_v2_20261119
~/mlx-27b/.venv/bin/python -m mlx_vlm.server --host 127.0.0.1 --port 8094 --prefill-step-size 128 --kv-bits 4 --kv-quant-scheme uniform --max-tokens 2048 > $W/server.$TAG.log 2>&1 &
SRV=$!
( while kill -0 $SRV 2>/dev/null; do echo "$(date -u +%T) $(top -l 1 -pid $SRV -stats mem | tail -1) $(memory_pressure | tail -1 | grep -o "[0-9]*%")"; sleep 2; done ) > $W/mem.$TAG.log &
for i in {1..120}; do curl -s http://127.0.0.1:8094/v1/models >/dev/null && break; sleep 5; done
echo "server up $(date -u)"
OPENAI_API_KEY=local /Users/lukaka/agent-workspace/projects/hegrounding/.venv/bin/python qwen_size_scaling_20261130/code/run_models.py --package qwen_size_scaling_20261130/pkg --model $MODEL --base-url http://127.0.0.1:8094/v1 --detail "" --temperature 0 --retries 1 --out $OUT "$@"
echo "client exit $? $(date -u)"
kill $SRV
echo "done $(date -u)"
