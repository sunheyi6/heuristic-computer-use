# Paired offline browser evaluation

The same 96 synthetic cases tested three policies on 2026-12-30. Round 2 missed 12 present targets. Round 3 recovered all 12. Compaction kept the score and added 11 actions.

| Policy | Passed | Present | Missing | Remixed layouts | Actions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Round 2 (baseline) | 84/96 | 36/48 | 48/48 | 20/24 | 649 |
| Round 3 (before compaction) | 96/96 | 48/48 | 48/48 | 24/24 | 794 |
| Frozen (compact) | 96/96 | 48/48 | 48/48 | 24/24 | 805 |

The holdout has 24 cases each for canvas taps, order lookup, CSV export and ticket creation. The 24 remixed layouts are included in the 96. Development used 24 separate seeds and scored 4, 21, 24 and 24 passes across rounds 1–3 and compaction.

## Replay one case

Run from this directory with Python 3.10+, the packages in [requirements.txt](requirements.txt) and Playwright Chromium installed. The page runs offline. No model or account is needed.

```sh
python -B -X utf8 replay.py --headless --stage 02 --seed 930839168
python -B -X utf8 replay.py --headless --stage frozen --seed 930839168
```

The first command exits 1 after a layout notice blocks the lookup. The second exits 0 with the requested order. Replay checks the evaluator and policy hashes.

[The plan](evidence/holdout/plan.json) and the three holdout `trials.jsonl` files share the same seed order. Count rows with `error == null` and sum `actions` to verify each `score.json`. The files come from `bb5cbc8`. Round 1 stack traces were reduced to exception names and messages.

<details>
<summary>中文翻译</summary>

## 离线浏览器配对评测

2026 年 12 月 30 日用同一组 96 个合成样本评测三版策略。第二轮漏掉 12 个实际存在的目标，第三轮全部找回。精简后通过数保持不变，动作数增加 11 次。

| 策略 | 通过 | 目标存在 | 目标缺失 | 重组布局 | 动作数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 第二轮（基线） | 84/96 | 36/48 | 48/48 | 20/24 | 649 |
| 第三轮（精简前） | 96/96 | 48/48 | 48/48 | 24/24 | 794 |
| 冻结版（精简后） | 96/96 | 48/48 | 48/48 | 24/24 | 805 |

留出集包含画布点击、订单查询、CSV 导出和工单创建各 24 例，其中 24 例采用重组布局。开发集另用 24 个种子，前三轮和精简版分别通过 4、21、24、24 例。

## 重放单个样本

在本目录使用 Python 3.10 或更高版本，装好 [requirements.txt](requirements.txt) 中的依赖和 Playwright Chromium 后，运行上方两条命令。页面离线运行，无需模型或账号。

第一条命令遇到改版提示，查询失败，退出码为 1。第二条命令查到指定订单，退出码为 0。重放会核对评测环境和策略的哈希。

[评测计划](evidence/holdout/plan.json)与三份留出集 `trials.jsonl` 的种子顺序一致。统计 `error == null` 的行数并累加 `actions`，即可核对各自的 `score.json`。文件来自 `bb5cbc8`，第一轮错误栈仅保留异常名称和消息。

</details>
