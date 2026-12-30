# Heuristic Computer Use 使用指南

本指南对应 [experiments 分支](https://github.com/sunheyi6/heuristic-computer-use/tree/experiments)。使用示例和测试时请下载这个分支。只想学习自己的任务，可直接[下载核心包](https://github.com/sunheyi6/heuristic-computer-use/releases/latest/download/hcu-core.zip)。

向你正在用的 AI 提供网站首页和目标。AI 用命令行观察网页、尝试导航、编写 Python 策略。独立核对通过后，导出的程序可以自己打开浏览器获取最新内容。页面变化时，另一个 AI 会话可以根据失败记录重新教学。

[陌生网站盲测与改版重学](examples/discovery/README.md) · [已登录 Chrome 账号盲测与日报](examples/creator/learned/README.md) · [自媒体模板](examples/creator/README.md) · [教学 Skill](skills/hcu-teach/SKILL.md) · [自定义任务](skills/hcu-teach/references/tasks.md) · [抖音示例](examples/douyin/task.json) · [两轮实测记录](examples/sessions/experiment.json)

## 安装

需要 Python 3.11+ 和 Chromium。以下命令在仓库根目录用 PowerShell 执行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\Activate.ps1
hcu --help
```

也可以直接调用 `.\.venv\Scripts\hcu.exe`，或在已装依赖的环境用 `python -m hcu`。核心依赖只有 Playwright 和 Python 标准库，不读取模型配置，不启动 AI 客户端。

## 从陌生网站开始

将 [hcu-teach](skills/hcu-teach/SKILL.md) 交给能使用 CLI 的 AI，提供首页和要取的内容即可。仓库不调用模型。教师在自己的会话中操作浏览器和写代码。以下为通用示例，先替换首页。

```powershell
hcu init articles --url "https://example.org/" --goal "找到文章列表第 2 页的前 5 篇，按顺序返回 title 和 url"
hcu explore articles
```

AI 从返回的文字和可见链接选择下一步。`hcu explore articles --follow "链接文字"` 会从首页重新开始。重复传入 `--follow` 可走多步，也可指定上一次观察到的完整链接或带引号的 `"#编号"`。本地探索轨迹在 `workspace/articles/exploration/`。AI 把导航、判空和字段提取逻辑写进 `workspace/articles/draft.py`，提交后由框架从首页用干净的浏览器执行。

```powershell
hcu teach articles workspace/articles/draft.py --teacher first
hcu status articles
```

到达 `REVIEW` 后，另一个独立会话仅凭首页、目标和输出格式在浏览器中重新读取，保存 JSON 数组到 `runs/reference.json`。不要将候选代码、轨迹或候选输出提供给核对者。由协调者用当前尝试编号核对。

```powershell
hcu verify articles runs/reference.json --attempt 1
hcu export articles runs/articles-v1
python runs/articles-v1/run.py --output runs/articles.json --failure-log runs/problem.json
```

- 初次提交只检查结果能否在页面上找到。独立读数、候选初次输出和全新浏览器重跑三者逐项一致才变为 `READY`。不一致时返回 `LEARNING`。命令行可以检查内容、顺序和尝试编号，无法证明对照文件是由谁填写的。
- 运行包只需 Python、Playwright 和 Chromium。只保存已核对的字段和条数，不保存参考答案。执行时重新读网页，并检查字段来源、条数、重复行和标题与链接的对应关系。字段齐全但业务含义变化时仍可能需要人工复核。
- 新模式覆盖公开网页上通过同源普通链接可到达的定长列表。每行是同样字段的对象，字段值为目标页可见的非空字符串或链接。匿名浏览器不继承登录态。表单、跨域跳转、必须点击 JS 按钮的页面或需要后台接口的任务请用下方模板模式。
- 遇到解析失败时，带上本次导出包的失败文件执行 `hcu relearn articles --failure runs/problem.json`，由 AI 再次探索、修改、提交并重新核对，导出到新目录。按退出码判断结果是否可用，失败时旧的输出文件会保留。

## 自媒体账号日报

[登录态实测](examples/creator/learned/README.md)从两个首页开始，通过 OpenCLI 在已有 Chrome 会话里探索。教师生成页面导航和字段读取步骤。通过独立比对后，导出的两份策略共用日报、历史库和定时任务。Chrome 模式使用 `hcu init --chrome`，已授权的公开 JSON 数据源使用 `--json`。两种模式的采集均可禁用第三方 Python 包。

[自媒体示例](examples/creator/README.md)使用只读数据任务。AI 学习如何整理账号统计，独立验收后导出 Python 程序，定时采集、按账号和日期保存历史，生成 HTML、Markdown 与 JSON。支持 X、YouTube 官方接口，以及可选的 FxEmbed 公开统计和本机已登录的 YouTube Studio。提供三天模拟回放，可脱离真实账号验证涨跌计算。

## 使用任务模板教学

把整个 [skills/hcu-teach](skills/hcu-teach) 目录交给支持 Skill 的工具。也可以让任何能读文件、写 Python 和运行命令的 AI 直接打开 `SKILL.md`。教师在自己的会话里工作，HCU 通过 CLI 返回 JSON。可以这样开始。

> 阅读 skills/hcu-teach/SKILL.md。用 examples/douyin 初始化 my-chart，观察训练页，自己编写策略并提交验收，直到 READY。不要看示例答案或独立验收数据。先不要访问外网。

自定义模板先定义目标、参数、可操作范围、训练案例和独立判断成功的依据。用户或 AI 可按照[任务编写指南](skills/hcu-teach/references/tasks.md)准备 `task.json` 和 `adapter.py`，然后运行 `hcu init my-task --from PATH`。这一步决定了程序实际验证的内容。比如查订单时，除了金额准确，还可以要求页面只收到一次正确的查询请求。

交接时保留同一个任务目录，通常是 `workspace/任务名/`。换一个会话读取 Skill 并运行 `hcu status 任务名`，就能找到当前版本、最好的一次提交及最近反馈。通过 `--home DIR` 或 `HCU_HOME` 可以指定其他工作区。工作区默认不提交到 Git。

## 复现抖音实验

下面使用两位教师实际提交的策略重放验收流程。全程使用本地样本和真实 Chromium，可在没有模型账号的环境中复现。请用新的任务名和导出目录，避免覆盖自己的工作。

```powershell
hcu init replay --from examples/douyin
hcu observe replay
hcu teach replay examples/sessions/v1.py --teacher session-a
hcu run replay --case snapshot
hcu run replay --case redesign
```

最后一行预期退出码为 2。v1 遇到模拟改版，进入 `NEEDS_RELEARNING` 并保留失败时的页面。重学会把这个失败案例加入训练，旧案例继续参与验收。

```powershell
hcu status replay
hcu relearn replay --holdout redesign-holdout
hcu observe replay
hcu teach replay examples/sessions/v2.py --teacher session-b
hcu run replay --case redesign --output runs/repaired.json
hcu export replay runs/replay-v2
python runs/replay-v2/run.py --case snapshot
```

### 联网执行

省略 `--case` 会打开[抖音公开热点榜](https://www.douyin.com/share/billboard)，读取页面可见文字，并用[抖音公开数据](https://www.iesdouyin.com/web/api/v2/hotsearch/billboard/word/)对照同一榜期的排名、标题和显示热度。核验通过才写结果。每次运行获取该时刻的快照，仓库不安装定时任务。

```powershell
hcu run replay --output runs/top20.json
python runs/replay-v2/run.py --output runs/latest.json --failure-log runs/problem.json
```

导出时复制整个目录到已安装 Python、Playwright 和 Chromium 的机器。用 `python run.py` 可独立运行，不需要源仓库、教师或教学记录。如果导出包执行失败，原工作区不会自动变化。拿对应版本产生的失败文件回到源工作区，运行 `hcu relearn replay --failure runs/problem.json`，让 AI 修复后导出到新目录。联网超时、参考数据暂时缺失或榜期错开时，保留当前版本，稍后重试。

### 这次实测的范围

2026-12-30，两次独立的 AI 会话使用同一个 Skill 和当前选定的模型。第一个会话从原版页面的可见文字编写 [v1](examples/sessions/v1.py)，第二个会话根据执行失败、原版代码和新观测写出 [v2](examples/sessions/v2.py)。两个会话没有共享对话历史。测试验证的是换会话交接，未做跨模型厂商评测。

| 场景 | 结果 |
| --- | --- |
| v1 原版 | 训练 1/1，独立验收 1/1，真实网页 20/20 |
| v1 模拟改版 | 时间文案、日期分隔符和榜单行布局变化，旧策略识别失败 |
| v2 新旧版 | 训练 2/2，独立验收 2/2，旧版无退化 |
| v2 独立导出 | 空目录内只复制导出包，模拟改版和真实网页均为 20/20 |

原版样本来自真实浏览器观测。改版用已有榜单重排成另一种页面结构，独立验收使用不同榜期。真实网站并未在实验中被修改。示例的入口和验收依据由任务定义提供，教师学习的是可执行策略。更早的[榜单探索](records/chart/README.md)和[本地交互实验](records/browser/README.md)也保留了失败记录和验证结果。

## 运行规则

- `LEARNING` 期间可通过文件或标准输入提交完整策略。模板模式下，只有训练通过集合严格扩大才更新最佳候选，训练和独立案例全通过才能升为 `READY`。失败候选会留档，当前版本不被替换。
- `READY` 允许执行或导出，主动更新先用 `relearn`。验证失败进入 `NEEDS_RELEARNING`。涉及点击、填写等操作的真实任务不会自动重放线上写入，需提供任务定义支持的安全回放案例。
- CLI 成功为 0，输入或配置错误为 1，候选未通过或任务执行未通过为 2，环境暂不可用为 3。命令行参数语法错误按 Python argparse 约定返回 2。
- 公开模式不加载网站适配器。模板模式中的任务适配器由任务所有者提供，作为可信 Python 代码执行。策略在单独的受限进程中运行，浏览器操作受白名单和预算约束。它不提供操作系统级沙箱。教师能够读取本地文件时，遵守独立验收边界仍依赖教学协议。
- 运行 `python -m unittest -v` 执行离线测试，涵盖操作权限、独立判分、候选退化、版本交接和导出包回传失败记录。
