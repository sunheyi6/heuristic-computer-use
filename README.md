# Heuristic Computer Use

**Teach a browser task with your AI. Run it again with Python.**

[Download the core ZIP](https://github.com/sunheyi6/heuristic-computer-use/releases/latest/download/hcu-core.zip) · [Experiment log](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/records) · [Teaching Skill](skills/hcu-teach/SKILL.md) · [中文使用指南](https://github.com/sunheyi6/heuristic-computer-use/blob/experiments/GUIDE.zh-CN.md)

Give a CLI-capable AI a homepage and a goal. It explores the site, writes a small Python function and revises it from failures. After verification, you can schedule the exported program on your own machine. It reads fresh data on every run, with no model client or API key for an LLM.

For example, an AI started on a community blog, found the second page and extracted the first five article links in order. A separate reader checked them. When a simulated redesign broke navigation, a new session learned a replacement that passed both layouts. [See the routes, attempts and four live runs](https://github.com/sunheyi6/heuristic-computer-use/blob/experiments/examples/discovery/experiment.json).

Other [experiments](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/records) cover 96 simulated browser tasks, [Douyin's top 20](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/records/chart) and an [X and YouTube daily report](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/examples/creator/learned). The report uses an approved public X data source and a signed-in YouTube Studio session. The three-day example uses simulated counts.

## Try it on your site

Extract the ZIP and open a terminal in the directory containing `pyproject.toml`. Use Python 3.11+ in a fresh virtual environment.

```sh
python -m pip install .
python -m playwright install chromium
hcu --help
```

Give your AI the [Skill](skills/hcu-teach/SKILL.md) and a request like this, replacing the homepage with your own.

> Read skills/hcu-teach/SKILL.md. Start at https://example.org/ and find the first five articles on page two. Return title and url in page order. Learn a task named articles. Stop at REVIEW and tell me the attempt number.

1. **Teach.** The AI uses `hcu init`, `explore` and `teach`. The code it writes stays in `workspace/`.
2. **Check.** In a separate session, give a reader only the homepage, goal and output format. Save its ordered JSON array as `workspace/reference.json`. Use the attempt number reported by `hcu status articles` in place of `1` below.
3. **Export.** Once the submitted output, independent reading and fresh run agree, HCU marks the task `READY`. Keep the exported directory together.

```sh
hcu verify articles workspace/reference.json --attempt 1
hcu export articles runs/articles-v1
python runs/articles-v1/run.py --output runs/articles.json --failure-log runs/failure.json
```

Schedule the last command with your operating system. Check its exit code before using the output. For a layout failure, run `hcu relearn articles --failure runs/failure.json`, give the task to an AI again, verify and export a new version.

## Let another AI use a verified task

Install the optional server with `python -m pip install ".[mcp]"`. Configure a trusted local MCP client to launch this stdio command, using absolute paths.

```sh
/path/to/python -m hcu --home /path/to/workspace mcp
```

Each verified read-only task appears under its task name. When teaching or repair changes the list, the server notifies connected clients. The browser runs locally. The client receives the task goal and successful result fields, so share only a dedicated workspace or append `--only articles`. For single-account tasks append `--pin account_id` to check the identity on every read. See the [Skill](skills/hcu-teach/SKILL.md) and [X and YouTube handoff](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/examples/creator/learned/mcp).

## When it is worth it

This is not a way to make one computer task faster. It pays off when the same task has to run many times between two changes to a page, and each of those runs would otherwise need a model.

The costs are: teaching once, teaching again when the layout changes (a saved failure record makes that shorter), and checking that a result is still the one you asked for.

- **Good fit:** the same task daily or weekly, on a page that changes every few months.
- **Wait:** a page under active development that is edited most days. Teaching it while it churns costs more than it saves; teach it once it settles, and only the parts your script depends on.
- **Not worth it:** one-off tasks, tasks whose target changes every time, or anything with side effects. Let a model do it live.

Teaching once is not a permanent proof of correctness. Each run is checked: the exported program exits non-zero and writes a failure log when the page no longer matches, and you hand that log to `hcu relearn` for a new teaching round. A change in meaning that still parses cannot be caught this way, only the fields you asked for can be reported.

## What ships

| Where | Contents |
| --- | --- |
| [Core ZIP](https://github.com/sunheyi6/heuristic-computer-use/releases/latest/download/hcu-core.zip) and `main` | Python CLI and runtime, teaching Skill, packaging files and this guide |
| [Experiments](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments) | The same core plus test cases, learned programs, sanitized records and replay instructions |
| Your machine | Workspaces, account configuration, browser sessions, private reports and exported programs |

For a Git checkout containing only the core history, use `git clone --single-branch --branch main https://github.com/sunheyi6/heuristic-computer-use.git`.

Public discovery currently reads fixed-length lists through same-origin links. Signed-in tasks need an authorized Chrome session and OpenCLI. Other tasks can use [custom definitions](skills/hcu-teach/references/tasks.md). Independent review depends on keeping the reader separate. HCU can check the data, but cannot establish who supplied the reference or catch every change in meaning.

This project applies the idea in [Jiayi Weng's Heuristic Learning post](https://x.com/Trinkle23897/status/2138187184964256041) to browser tasks. Learning here means improving executable rules from feedback. Model weights stay unchanged.

<details>
<summary>中文翻译</summary>

## 让 AI 教一次，以后用 Python 执行

[下载核心包](https://github.com/sunheyi6/heuristic-computer-use/releases/latest/download/hcu-core.zip) · [查看实验记录](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/records) · [教学 Skill](skills/hcu-teach/SKILL.md) · [完整使用指南](https://github.com/sunheyi6/heuristic-computer-use/blob/experiments/GUIDE.zh-CN.md)

给能操作命令行的 AI 一个首页和目标，它会探索网页、编写 Python 函数，并根据失败记录修正。验收通过后，导出的程序每次重新读取数据，可以交给本机定时执行，无需大模型或模型密钥。

例如，AI 从一个社区博客首页找到第 2 页，按顺序提取前 5 篇文章的标题和链接，由另一个会话独立核对。模拟改版导致旧策略失效后，新会话写出的策略通过了新旧两种布局。[查看探索步骤、提交记录和四次真实运行](https://github.com/sunheyi6/heuristic-computer-use/blob/experiments/examples/discovery/experiment.json)。

其他[实验](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/records)包括 96 个模拟浏览器样本、[抖音热榜前 20 条](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/records/chart)和 [X 与 YouTube 日报](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/examples/creator/learned)。日报使用用户授权的 X 公开数据源和已登录的 YouTube Studio，三天涨跌示例采用模拟数据。

### 在自己的网站上试用

解压后进入包含 `pyproject.toml` 的目录，使用 Python 3.11 以上的新虚拟环境。

```sh
python -m pip install .
python -m playwright install chromium
hcu --help
```

把下面这段交给能读写文件、执行命令的 AI，把示例首页换成你的网站。

> 阅读 skills/hcu-teach/SKILL.md。从 https://example.org/ 首页出发，按页面顺序找到第 2 页的前 5 篇文章，返回 title 和 url。任务名用 articles。到 REVIEW 时停下，告诉我尝试编号。

1. **教学。** AI 用 `hcu init`、`explore` 和 `teach` 探索并提交代码，学习记录保存在本机 `workspace/`。
2. **核对。** 新开独立会话，只提供首页、目标和输出格式，让它按页面顺序把 JSON 数组保存为 `workspace/reference.json`。用 `hcu status articles` 显示的尝试编号替换下面的 `1`。
3. **导出。** 首次提交结果、独立读数和重新执行结果一致才会进入 `READY`。保留完整的导出目录。

```sh
hcu verify articles workspace/reference.json --attempt 1
hcu export articles runs/articles-v1
python runs/articles-v1/run.py --output runs/articles.json --failure-log runs/failure.json
```

用系统定时任务执行最后一行。先检查退出码，再使用输出文件。网站改版导致执行失败时，运行 `hcu relearn articles --failure runs/failure.json`，让 AI 接手重学，重新验收并导出新版本。

### 让另一个 AI 使用已学会的任务

运行 `python -m pip install ".[mcp]"` 安装可选服务。在可信的本地 MCP 客户端中配置以下 stdio 启动命令，两个路径都用绝对路径。

```sh
/path/to/python -m hcu --home /path/to/workspace mcp
```

已验收的只读任务会以任务名自动注册。教学和重学改变工具列表时，服务会通知客户端。浏览器在本地运行，客户端可以看到目标描述和成功返回的字段。建议使用独立工作区，或追加 `--only articles` 限定任务。单账号任务可以追加 `--pin account_id`，每次都核对身份。详见[教学 Skill](skills/hcu-teach/SKILL.md)和 [X、YouTube 跨会话调用示例](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments/examples/creator/learned/mcp)。

### 什么时候用、什么时候别用

它不是让一次电脑操作变快，而是在两次页面变化之间、同一个任务要白跑很多次时才有收益；这些运行本来每次都得叫模型。

成本在三处：教一次；页面改版后重学一次（有失败记录会更快）；每次运行都要核对结果是不是你要的。

- **适合：** 同一任务每天或每周跑，页面几个月才变一次。
- **先别教：** 正在密集开发、天天改的页面。边改边教，维护比省下来的多；等稳定了再教，而且只教脚本依赖的那部分。
- **不划算：** 一次性的、每次目标都不一样的、带写操作副作用的。直接让模型当场做更便宜。

教一次不等于永远正确。每次运行都在验：页面不再匹配时，导出的程序会以非零退出码结束并写出失败日志，把它交给 `hcu relearn` 再教一轮。改版后还能解析、但含义变了的情况，这套方法抓不到，只保证你指定的那些字段。

### 下载内容

| 位置 | 内容 |
| --- | --- |
| [核心包](https://github.com/sunheyi6/heuristic-computer-use/releases/latest/download/hcu-core.zip) 和 `main` | Python 命令行、运行时、教学 Skill、安装配置和本说明 |
| [实验分支](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments) | 同一份核心、测试、学到的代码、脱敏记录与复现步骤 |
| 用户本机 | 工作区、账号配置、浏览器会话、私人日报和导出的程序 |

只克隆核心分支及其历史，可运行 `git clone --single-branch --branch main https://github.com/sunheyi6/heuristic-computer-use.git`。

公开网页模式支持通过同源链接获取固定条数的列表。登录模式需要授权的 Chrome 会话和 OpenCLI。其他场景可以[自定义任务](skills/hcu-teach/references/tasks.md)。独立核读依靠会话隔离。程序能检查数据是否一致，无法判断对照文件由谁填写，也无法发现所有业务含义变化。

本项目把[翁家翌介绍的 Heuristic Learning 思路](https://x.com/Trinkle23897/status/2138187184964256041)用于浏览器任务。学习的产物是根据反馈改进的可执行规则，模型权重保持不变。

</details>
