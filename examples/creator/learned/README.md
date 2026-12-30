# 从账号首页学习自媒体日报

[通过 MCP 把两份已验收策略交给另一个 AI](mcp/README.md) · [查看自动注册和真实调用记录](mcp/experiment.json)

两位独立教师分别使用用户当前登录的 Chrome，从 [X 首页](https://x.com/) 和 [YouTube 首页](https://www.youtube.com/) 开始。两个会话的站点输入只有首页和目标。通用浏览器工具、只读边界、输出格式与执行协议由框架提供。没有向教师提供账号值、二级页面地址、旧适配器、抓取代码或参考答案。

教学时用 OpenCLI 的通用浏览器命令查看页面，策略包含页面步骤和 Python 解析函数。框架检查可见匹配、主机、数据来源和输出结构。独立会话从两个首页重新核读，协调者用 `verify` 将独立读数与初次结果和新进程复跑结果逐项比对。独立性依赖于会话隔离。旧版自媒体示例保留，其数据源适配器与已有策略未进入新包。日报存储、快照差值、渲染和定时调度沿用原实现。

## 真实学习结果

| 阶段 | 来源与证据 | 使用范围 |
| --- | --- | --- |
| [X 账号](x_chrome.py) | 从本人资料入口进入，检查可编辑身份和用户名，读取粉丝、关注和帖子。数字 ID 由公开横幅图片地址定位 | 用户发起的账号核读。第一轮没有匹配到所有字段，原代码再次执行和独立复核通过。无横幅、不同语言或缩写计数的账户可能需要重学 |
| [X 日常读取](x_public.py) | Chrome 盲测完成后，协调者提供用户之前授权的 FxEmbed 公开接口。教师根据响应另写字段选择和解析，核对用户名与数字 ID | 仅用公开数字 ID 访问第三方，可能有缓存。不发送 Chrome 登录凭据。未把 X 网页操作放入定时任务 |
| [YouTube 账号](youtube_chrome.py) | 识别账号菜单，跟随可见工作室链接，根据当前路径、频道身份、期限和指标标签读取订阅数与近 28 天统计 | 定时任务中每次重新从首页导航。菜单、频道或指标缺失时不写假数据 |

独立核读者直接看到 X 的 5 项字段。数字 ID 另与之前的本地绑定、公开统计响应比对。YouTube 的 6 项字段由核读者直接确认。三份策略原文及各次提交的摘要见 [实验记录](experiment.json)。发布到其他机器前请按目标站点的授权方式接入，参阅 [X 自动化规则](https://help.x.com/en/rules-and-policies/x-automation) 与 [YouTube 服务条款](https://www.youtube.com/static?template=terms)。浏览器登录状态并不代表已取得平台的自动化许可。

## 从头教学

使用 [hcu-teach](../../../skills/hcu-teach/SKILL.md)，在独立空目录内给每位教师提供一个首页和目标。教师只能使用通用浏览器命令，不要给出本目录、其他教师记录或旧程序。账户资料仅在本地保留。需要已连接的 Chrome、OpenCLI 扩展、Node.js 和 Python 3.11+。

```powershell
opencli doctor
python -B -S -m hcu init profile-browser --url https://x.com/ --chrome --goal "从登录用户首页定位本人的公开账号，读取数字 ID、用户名、显示名、准确的粉丝数、关注数和帖子数。"
python -B -S -m hcu init channel-browser --url https://www.youtube.com/ --chrome --goal "从当前登录用户首页定位本人的频道，读取频道 ID、名称、当前订阅、过去 28 天观看次数、观看小时和订阅净增长。"
```

使用新任务名避免覆盖现有记录。以频道为例，教师完成探索后提交自己的草稿。另一位读者直接从页面写下 JSON 数组，使用当前尝试编号核对。每个账号只返回一条记录。

```powershell
python -B -S -m hcu teach channel-browser workspace/channel-browser/draft.py
python -B -S -m hcu verify channel-browser runs/reader/youtube.json --attempt 1
```

X 账号核读按相同流程进行。日常公开统计任务只在已获授权并核对账号后接入。下面的 `$id` 取自已核实的本机配置。对照文件包含 Chrome 核读的 X 字段和已确认的公开数字 ID。三个示例的完整字段格式以实际学习的返回值为准。

```powershell
$id = (Get-Content -Raw workspace/creator-accounts.json | ConvertFrom-Json).x.id
python -B -S -m hcu init profile-daily --url 'https://api.fxtwitter.com/2/profile/id:{id}' --json --sample-id $id --goal "读取并核验绑定公开数字 ID 的账号名、粉丝、关注和帖子总数。"
python -B -S -m hcu teach profile-daily workspace/profile-daily/draft.py
python -B -S -m hcu verify profile-daily runs/reader/x-bound.json --attempt 1
```

## 导出与独立运行

复制 [配置示例](../accounts.example.json) 到本机的 `workspace/creator-accounts.json`，填好核实的账号，X 用户名不含 @。不要覆盖已有配置。只有两份日报策略都处于 READY 时才导出。以下使用新目录，示例命令不重新注册计划任务。

```powershell
python -B -S -m examples.creator.export profile-daily workspace/creator-new --youtube channel-browser
python -E -B -S -X utf8 workspace/creator-new/daily.py --config workspace/creator-accounts.json --out runs/creator
```

- 每日包不依赖项目目录或模型服务，仍需联网和已连接的正确 Chrome 账号。将整个目录复制到目标机器，保留本地配置。Windows 定时程序与 [原有示例](../README.md) 共用 `schedule.ps1`。用户需要已登录 Windows。
- 最新报表位于 `runs/creator/live/report.html`，按日归档。账号、平台、来源、日期一致才比较，缺少前日时不填 0。28 天统计不等于单日变化。
- 网络或登录失败检查 `live/latest.json`。字段失效时用 `hcu relearn 任务名 --failure 失败文件` 将问题交回对应任务，重新观察并独立复核。导出到新目录，保留原输出目录以延续历史。
- 可用 `python -B -S -m examples.creator.learned.replay workspace/creator-new runs/creator-blind` 重放这两份日报策略。它在本地替换采集输入，验证三天不同的粉丝和订阅读数，模拟数据只写入单独的 demo 目录。[第一天](../../../records/reports/day-1.md)、[第二天](../../../records/reports/day-2.md)、[第三天](../../../records/reports/day-3.md)的模拟日报可直接浏览。
