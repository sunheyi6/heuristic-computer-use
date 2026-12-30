# Experiment log

[Get the core](https://github.com/sunheyi6/heuristic-computer-use/releases/latest/download/hcu-core.zip) · [Browse all examples](../examples) · [中文复现指南](../GUIDE.zh-CN.md)

The experiments ask a practical question. After an AI learns a task, can a small program repeat it with fresh data and no model calls? The seven studies below were recorded on 2026-12-30. Each row separates what the teacher received from what actually ran.

| Study | Given to the AI | Observed result |
| --- | --- | --- |
| [1. Browser workbench](browser/README.md) | Four synthetic tasks, visible controls and feedback | The first complete policy passed 84 of 96 held-out cases. After feedback it passed 96. A shorter version also passed 96. Half the cases had no target. |
| [2. Live Douyin chart](chart/README.md) | A chart page and a top-20 objective | The first attempt failed on an import. A revised reader matched rank, title and displayed heat in four checks across two chart updates. |
| [3. Teaching across sessions](../examples/sessions/experiment.json) | [Douyin task definition](../examples/douyin/task.json), captured pages and a separate checker | [v1](../examples/sessions/v1.py) failed on a simulated layout change. A second teacher produced [v2](../examples/sessions/v2.py). Its exported program passed 20/20 on both the changed layout and the live page. |
| [4. Creator metrics from fixtures](../examples/creator/README.md) | Source adapters, synthetic inputs and a daily report engine | A missing sign on a zero change broke v1. [v2 passed](../examples/creator/experiment.json) 7 training cases and 6 held-out cases. [Example report](reports/template.md) |
| [5. Public homepage](../examples/discovery/README.md) | A blog homepage and a goal, with no site-specific starter code | An independent reader confirmed the first five articles on page two. [Four live standalone runs](../examples/discovery/experiment.json) matched. The local replay also tests content changes, broken navigation, missing extraction and relearning. |
| [6. Signed-in homepages](../examples/creator/learned/README.md) | X and YouTube homepages, goals and access to an authorized Chrome session | [Three policies](../examples/creator/learned/experiment.json) passed verification. The first X read failed, then passed with the same code. The isolated daily runner and a manually triggered scheduled task exited successfully, with zero duplicate rows. |
| [7. MCP handoff](../examples/creator/learned/mcp/README.md) | Fresh teaching, an independent reader and a local MCP server | Two verified tools appeared in a connected client. Another AI discovered them and called both. [See the events](../examples/creator/learned/mcp/experiment.json). |

**What the homepage run proves.** The AI learned the page navigation and extraction rules. A reader confirmed five visible X fields and six YouTube fields. The numeric X ID was checked separately. After the browser experiment, the coordinator supplied the approved FxEmbed endpoint for daily X data. YouTube uses Studio in Chrome. Storage, date comparisons, report rendering and scheduling came from the existing example.

**What the daily numbers mean.** The real run establishes a baseline. The [first](reports/day-1.md), [second](reports/day-2.md) and [third](reports/day-3.md) reports use synthetic data to exercise both gains and losses. X changes by +32 then −4. YouTube changes by +10 then −2. These are separate from the earlier template demo.

## Reproduce locally

Clone the experiment branch into a separate directory so a new teacher cannot see earlier solutions. Use Python 3.11+ in a virtual environment.

```sh
git clone --single-branch --branch experiments https://github.com/sunheyi6/heuristic-computer-use.git hcu-lab
cd hcu-lab
python -m pip install .
python -m playwright install chromium
python -B -X utf8 -m examples.discovery.replay
python -m unittest -q
```

The replay uses a local web server and Chromium. To run a fresh blind test, start with the [core](https://github.com/sunheyi6/heuristic-computer-use/tree/main) and a different homepage. Keep the independent reader away from the candidate and its outputs.

This branch starts from a sanitized snapshot. The labels `bb5cbc8` in the workbench, `715e4fd` in chart fixtures and `9c58d16` in the blog record identify local revisions. Historical captures, model conversations, login material and private account reports stay off GitHub. The public chart fixtures contain the chart text and matching values needed for replay.

<details>
<summary>中文翻译</summary>

## 实验记录

[下载核心包](https://github.com/sunheyi6/heuristic-computer-use/releases/latest/download/hcu-core.zip) · [查看全部示例](../examples) · [完整复现指南](../GUIDE.zh-CN.md)

AI 学会一项任务后，导出的程序能否在没有大模型参与的情况下读取最新数据？以下七组实验记录于 2026 年 12 月 30 日。表中分别列出了教学时提供的信息和实际验证的结果。

| 实验 | 预先提供 | 结果 |
| --- | --- | --- |
| [1. 浏览器工作台](browser/README.md) | 四类模拟任务、可见控件和失败反馈 | 同一组 96 个留出样本中，首个完整策略通过 84 个，反馈修复后通过 96 个，精简后仍通过 96 个。其中 48 个样本没有目标对象。 |
| [2. 抖音实时榜单](chart/README.md) | 榜单页和获取前 20 条的目标 | 第一轮因导入模块失败，修改后四次核验通过，覆盖两个榜期，逐项核对名次、标题和显示热度。 |
| [3. 跨会话重学](../examples/sessions/experiment.json) | [抖音任务定义](../examples/douyin/task.json)、页面样本和独立判分 | [v1](../examples/sessions/v1.py) 在模拟改版后失效。另一会话生成 [v2](../examples/sessions/v2.py)，独立执行时在改版样本和真实网页均通过 20/20。 |
| [4. 自媒体数据模板](../examples/creator/README.md) | 数据源适配器、模拟输入和日报程序 | v1 误判未带正负号的零变化。[v2 通过](../examples/creator/experiment.json) 7 个训练样本和 6 个独立验收样本。[查看模拟日报](reports/template.md) |
| [5. 公开网站首页盲测](../examples/discovery/README.md) | 博客首页和目标，未提供站点代码 | 独立会话核对了第 2 页的前 5 篇文章。[四次真实独立运行](../examples/discovery/experiment.json)均匹配。本地回放覆盖内容刷新、去掉翻页、去掉提取和改版重学。 |
| [6. 已登录账号首页盲测](../examples/creator/learned/README.md) | X 和 YouTube 首页、目标、已授权的 Chrome 会话 | [三份策略](../examples/creator/learned/experiment.json)通过核对。X 首次读取失败，原代码重试通过。隔离执行和手动触发定时任务均成功，重复写入 0 条。 |
| [7. MCP 跨会话调用](../examples/creator/learned/mcp/README.md) | 新会话教学、独立核读、本机 MCP 服务 | 两个任务验收通过后自动注册，另一个 AI 自行发现并调用。[查看过程记录](../examples/creator/learned/mcp/experiment.json)。 |

**首页盲测学到了什么。** AI 学会网页导航和字段提取。独立核读者确认了 X 的 5 个可见字段、YouTube 的 6 个字段，X 数字 ID 另行核实。浏览器探索完成后，协调者提供了获准使用的 FxEmbed 接口用于 X 日常读取。YouTube 使用 Chrome 中的 Studio。数据入库、逐日对比、日报渲染和调度沿用了已有示例。

**日报数字如何理解。** 真实运行建立了基线。[第一天](reports/day-1.md)、[第二天](reports/day-2.md)和[第三天](reports/day-3.md)的示例使用模拟数据验证涨跌。X 先增 32 再减 4，YouTube 先增 10 再减 2。早期模板示例使用另一组模拟数据。

### 本地复现

把实验分支克隆到单独的目录，避免新教师接触历史答案。使用 Python 3.11 以上的虚拟环境。

```sh
git clone --single-branch --branch experiments https://github.com/sunheyi6/heuristic-computer-use.git hcu-lab
cd hcu-lab
python -m pip install .
python -m playwright install chromium
python -B -X utf8 -m examples.discovery.replay
python -m unittest -q
```

回放使用本地网页服务和 Chromium。重新盲测时，从[核心分支](https://github.com/sunheyi6/heuristic-computer-use/tree/main)开始，换一个首页，独立核读者不接触候选代码或输出。

公开分支从脱敏快照开始。工作台中的 `bb5cbc8`、抖音样本中的 `715e4fd` 和博客记录中的 `9c58d16` 是当时的本地版本号。原始截图、模型会话、登录资料和私人日报留在本机。公开榜单样本保留回放所需的榜单文本及对照值。

</details>
