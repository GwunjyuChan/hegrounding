# Qwen3.5 规模对比：运行设置记录（2026-11-30，Mac mini）

配套结果：`qwen_size_scaling_results_20261130.md`。本文件只记录怎么跑的，便于复现。

## 模型与权重

| 标签 | Hugging Face 名称 | revision | 本地路径 | 大小 |
|---|---|---|---|---|
| qwen3.5-9b-4bit | mlx-community/Qwen3.5-9B-4bit | 8b2b98c00a6b4d291155e4890773ca8f769aee53 | ~/models/mlx-community/Qwen3.5-9B-4bit | 5.6 GB |
| qwen3.5-2b-4bit | mlx-community/Qwen3.5-2B-4bit | 674aaa7240b91e8012fcad5d791b7dfe5ba90207 | ~/models/mlx-community/Qwen3.5-2B-4bit | 1.6 GB |

下载命令见 `logs/dl.sh`（`hf download … --revision <rev> --local-dir …`，huggingface_hub 2.4.0），日志 `logs/dl.log`。
选这两个模型的原因：Qwen3.8 家族没有 9B / 2B，所以改用官方 Qwen3.5 的同系列小模型。注意它和主表的 Qwen3.8-27B 不是同一代，规模对比里混着代际差异。

## 运行环境

- 机器：Mac mini，Apple M6，24 GB 统一内存，macOS 27.2.1。
- 服务端：`~/mlx-27b/.venv`，mlx-vlm 0.8.0，mlx 0.32.4（Python 3.12）。
- 客户端：hegrounding `.venv/bin/python` 运行 `code/run_models.py`（sha256 814f4360…，与主表同一脚本）；只调用本地端口，没有调用付费 API，也不经过 hermes/tools。
- 模型 server 内存峰值（`logs/mem.*.log`，top 的 mem 列）：9B 约 17 GB（最大图时），2B 约 11 GB。

## Server 命令（与主表 27B 一致）

```
~/mlx-27b/.venv/bin/python -m mlx_vlm.server --host 127.0.0.1 --port 8094 \
    --prefill-step-size 128 --kv-bits 4 --kv-quant-scheme uniform --max-tokens 2048
```

完整启动脚本见 `logs/run.sh`：先起 server，等 `/v1/models` 可用后跑客户端，客户端结束后由脚本 kill 掉 server。整个过程套在 `nohup caffeinate -dimsu` 里。9B 和 2B 依次各用一个 server（端口都是 8094），不同时运行。Gemma 的 llama-server（8082）没有动过。

## 客户端命令

```
OPENAI_API_KEY=local .venv/bin/python qwen_size_scaling_20261130/code/run_models.py \
    --package qwen_size_scaling_20261130/pkg --model <本地权重路径> \
    --base-url http://127.0.0.1:8094/v1 --detail "" --temperature 0 --retries 1 \
    --out qwen_size_scaling_20261130/runs/<标签>.raw.jsonl
```

（在 `benchmark/exports/eval_v2_20261119` 目录下运行；冒烟测试另加 `--ids MF0005 NC2-SP-048 NC2-SP-060`，输出写到 `runs/smoke/`。）

## 解码与输入参数

- temperature 0；请求里只带 `model` 和 `temperature`，每一行的 `request_params` 都核对过。
- max_tokens 2048：由 server 的 `--max-tokens 2048` 设置，server 日志每个请求都显示 `max_tokens=2048`。
- 不开 thinking：请求里没有指定 `enable_thinking`，mlx-vlm 0.8.0 会自动传 `enable_thinking=False`（`prompt_utils.py`）。9B 的模板默认是开 thinking 的，2B 的模板默认关，传了这个参数后两者效果一样。两个模型的回复里都没有 `<think>`。
- 图片按原分辨率发送（base64），不设 `image_max_pixels`（每行都是 null）。
- 每题单独调用一次，没有多轮对话。

## 题目与提示词

- 题目包：`pkg/tasks.jsonl`（sha256 fc8e779d2d38b0f944126acb6d59a2382c37959e1bd5208f583d5e91458b8948），260 题，`pkg/ids.txt`（sha256 9b62aac0…）；81 张图已核对（`imgcheck.txt`）。
- prompt_version：`grounding-v2-nonone-20261128`（去掉 none 选项的版本，与主表 Qwen3.8-27B no-none 重跑相同）。
- 260 题的 system prompt 完全相同，sha256 db997bd2c804795f66ba93e3987c47fcb8dc0f9e18743837f2ddcd3daa3df44b。
- 平均 prompt 长度 7 593 token（两个模型相同），最大图 NC2-SP-048 为 16 616 token。

## 耗时

| 模型 | 冒烟（3 题） | 260 题开始–结束（UTC） | 墙钟 | 单题平均 / 中位 / 最长 | finish=length | API 错误 |
|---|---|---|---|---|---|---|
| 9B | 08:22–08:27 | 08:28:04 – 09:54:06 | 86 分钟 | 19.9 / 10.8 / 154 s | 2 | 0 |
| 2B | 09:54–09:58 | 09:58:36 – 10:54:08 | 56 分钟 | 12.8 / 5.3 / 120 s | 28 | 0 |

2B 的 finish=length 主要是重复输出同一个坐标，直到写满 2048 token。两个模型 260 题都是一次跑完，没有中断，也没有用到断点续跑。

## 文件

- 原始回复：`runs/qwen3.5-9b-4bit.raw.jsonl`（sha256 dd4c41e2…0f9f），`runs/qwen3.5-2b-4bit.raw.jsonl`（sha256 89a9614c…d22f）
- 统一宽松解析后的结果：`runs/<标签>.lenient.raw.jsonl`
- 评分：`scores/<标签>.pred.json`、`scores/<标签>.score_polygon.json`、`scores/<标签>.parse_log.json`；诊断：`scores/<标签>.diag_{px,k1000}.*`；汇总：`scores/results_qwen_size_scaling_20261130.json`
- 评分脚本：`code/score_size_scaling.py`（新写的；调用的 `make_lenient_final260.py`、`convert_predictions.py`、`eval_geometry.py` 都没有改，sha256 与 `files.sha256` 一致）
- 日志：`logs/`（run.sh、客户端输出、server 日志、内存日志、下载日志）
