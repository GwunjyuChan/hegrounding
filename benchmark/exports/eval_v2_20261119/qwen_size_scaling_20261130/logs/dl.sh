#!/bin/zsh
H=~/mlx-27b/.venv/bin/hf
$H download mlx-community/Qwen3.5-9B-4bit --revision 8b2b98c00a6b4d291155e4890773ca8f769aee53 --local-dir ~/models/mlx-community/Qwen3.5-9B-4bit
$H download mlx-community/Qwen3.5-2B-4bit --revision 674aaa7240b91e8012fcad5d791b7dfe5ba90207 --local-dir ~/models/mlx-community/Qwen3.5-2B-4bit
echo ALLDONE
