# Two creator tools learned by one AI and called by another

[Teaching Skill](../../../../skills/hcu-teach/SKILL.md) · [X policy](x_metrics.py) · [YouTube policy](youtube_metrics.py) · [Experiment log](experiment.json) · [Client](client.py)

On 2026-12-30 a fresh teacher used the Skill and generic CLI in an empty task directory. It learned YouTube navigation from the homepage in an authorized Chrome session. For X the coordinator supplied a previously approved FxEmbed URL and a verified public numeric ID. The teacher learned the response fields. A separate reader visited both homepages without the candidate, then the coordinator verified each task against the independent records and a fresh run.

| Tool | Teaching | Independent MCP call |
| --- | --- | --- |
| `x_metrics` | First attempt passed. Five fields checked on X. ID checked against the existing local binding. | 0.812 s |
| `youtube_metrics` | Two attempts missed the account menu. The identical policy passed on attempt three. Six Studio fields checked. | 13.336 s |

One connected SDK client initially saw no tools. It received two list-change notifications as the tasks reached `READY`. Both tools rejected an extra `id` argument. A separate AI used the official Python SDK to discover the tools by description and call each once over stdio. Both returned current values matching the independent records. Times cover those individual calls only. A separate native CLI launch could not use the configured model with the local login and made no tool calls.

The local report writer checked the two returned snapshots against the configured accounts. Processing them twice left two rows for that date. No previous day was available. The 28-day net subscription change is a different measure. Private data stays out of the experiment log.

## Reproduce

1. In the `experiments` checkout install `python -m pip install ".[mcp]"`. Set up Chrome and OpenCLI as in the [account guide](../README.md). Use a new workspace. Have a teacher use the [Skill](../../../../skills/hcu-teach/SKILL.md) with the two goals in [experiment.json](experiment.json). Supply only the approved public X source and local sample ID, plus the YouTube homepage. Keep these policies away from the teacher for a blind run.
2. Name the tasks `x_metrics` and `youtube_metrics`. The recorder expects the fields listed in the log, with integer counts, a floating point watch duration, and IDs as strings. Use `hcu --home PATH` on every teaching command. A separate reader supplies one JSON array per tool. Run `hcu --home PATH verify NAME FILE --attempt N` for the current attempt.
3. The server can be connected before verification. Point a trusted MCP client at this stdio configuration, replacing the paths. Each command runs in the environment with the optional SDK. The client can see returned account fields. No model configuration or credentials go in the server definition.

```json
{
  "mcpServers": {
    "hcu": {
      "command": "/absolute/path/to/python",
      "args": ["-m", "hcu", "--home", "/absolute/path/to/tasks", "mcp", "--pin", "account_id"]
    }
  }
}
```

4. Chrome opens in the background by default. In the packaging check a hidden tab never rendered the account menu. If that happens, set `"env": {"OPENCLI_WINDOW": "foreground"}` next to `"command"` in the client configuration or set the environment variable before running the Python example. This opens a temporary foreground window. A hidden-tab timeout leaves the task verified.
5. Give another AI only the goal. Ask it to use the available MCP tools to read X followers, following and post count, then YouTube subscribers, views, hours watched and net subscription change over the last 28 days. Both tools accept `{}`. Refresh the client list if it does not process notifications.
6. To replay with the included SDK client, copy the [configuration example](../../accounts.example.json) into a private file and set your own account bindings. The following command runs both tools again and creates an independent local report. When you already have successful tool responses, pass a mapping of tool names to `structuredContent` into `client.report(responses, config, out, day)` to avoid another read.

```sh
python -m examples.creator.learned.mcp.client --home PATH --config workspace/creator-accounts.json --out runs/mcp-report
```

<details>
<summary>中文翻译</summary>

## 一个 AI 教学，另一个 AI 调用

2026 年 12 月 30 日，新会话根据 Skill 和通用 CLI 在空工作区教学。YouTube 从首页出发，在已授权的 Chrome 会话里探索进入 Studio 的路径。X 由协调者提供已获准使用的 FxEmbed 公开地址和核实过的公开数字 ID，教师学习响应字段。独立读者从两个首页核读，未看到候选策略。协调者核对了提交结果、独立读数和重新执行结果。

| 工具 | 教学过程 | 独立 MCP 调用 |
| --- | --- | --- |
| `x_metrics` | 首次通过。在 X 页面核对 5 个字段，数字 ID 另与本机原有绑定核对。 | 0.812 秒 |
| `youtube_metrics` | 前两次没找到账号菜单，同一份代码第三次通过，核对 6 个 Studio 字段。 | 13.336 秒 |

同一个在线 SDK 客户端开始时看不到任何工具，两个任务分别达到 `READY` 后收到了两次列表更新通知。两个工具都拒绝外部改写 `id`。另一个独立 AI 通过官方 Python SDK 和 stdio 自行发现并各调用一次，返回值与独立核读一致。耗时只代表这两次工具调用。另一次原生 CLI 尝试因本机登录方式不支持配置的模型而未发起工具调用。

本地日报程序将两份快照与账号配置核对，同日重复处理后仍只有两条记录。没有前一天的数据，近 28 天净增长单独展示。实验日志不含私人数据。

### 复现方法

1. 在 `experiments` 分支运行 `python -m pip install ".[mcp]"`，按[账号说明](../README.md)配置 Chrome 和 OpenCLI。使用新工作区，交给教师 [Skill](../../../../skills/hcu-teach/SKILL.md) 和[日志](experiment.json)中的两个目标。提供获准的 X 公开数据源及本机样本 ID，YouTube 只给首页。盲测时不让教师看到这里的策略。
2. 任务分别命名为 `x_metrics` 和 `youtube_metrics`。按记录中的字段约定输出，计数用整数，小时用浮点数，ID 用字符串。教学命令统一使用 `hcu --home PATH`。独立读者为两个工具分别提供 JSON 数组，用 `hcu --home PATH verify NAME FILE --attempt N` 核对当前尝试。
3. 可以在核对前连接服务。将上方 JSON 中的解释器和工作区改成绝对路径，交给可信的 MCP 客户端。解释器要装好可选 SDK，调用方可以看到账号字段。服务配置无需模型或密钥。
4. Chrome 默认在后台打开。打包验证时出现过隐藏标签不渲染账号菜单的情况。遇到此问题，可在客户端配置中与 `"command"` 同级添加 `"env": {"OPENCLI_WINDOW": "foreground"}`，或在运行 Python 示例前设置该环境变量。这会临时打开前台窗口。隐藏标签超时后，任务保留验收状态。
5. 另开 AI 会话，只给出读取 X 粉丝、关注、帖子总数，以及 YouTube 当前订阅、近 28 天观看次数、小时和订阅净增长的目标。两个工具都接收 `{}`。客户端如果不处理更新通知，需要刷新工具列表。
6. 复现 SDK 调用时，将[配置示例](../../accounts.example.json)复制到本机私有文件并填入自己的绑定。上方 Python 命令会重新调用两个工具并独立生成日报。如已取得成功结果，把工具名到 `structuredContent` 的映射传给 `client.report(responses, config, out, day)`，可以直接生成日报，省去重复采集。

</details>
