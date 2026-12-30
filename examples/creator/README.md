# 自媒体运营日报

这个独立示例每天采集一个 X 账号和一个 YouTube 频道，写入 SQLite，生成可离线阅读的 HTML、Markdown 和 JSON。采集过程不调用模型。日报中的数字由独立校验通过后写入，同一账号同一天重复执行只更新一条记录。

## 两种教学入口

要从已登录的 Chrome 首页开始，请阅读[首页盲测与日报](learned/README.md)。下文保留早期的模板方式，适配器预先提供数据，AI 学习字段转换。

## 第一次教学

在仓库根目录使用 Python 3.11+。选择一个新的任务名，后续保持工作区一致。下面的命令用 `-S` 禁用第三方 Python 包，示例的核心执行路径只依赖标准库。

```powershell
python -B -S -m hcu init creator --from examples/creator/task
python -B -S -m hcu status creator
```

将 [hcu-teach](../../skills/hcu-teach/SKILL.md) 交给能使用命令行的 AI。可以直接说：

> 按这个 Skill 接手 creator。只观察训练案例，按目标把不同来源的账号数据转成统一结果。不要接触真实账号、密钥、示例答案或独立验收输入。根据失败反馈改进，达到 READY 后停止。

任务所有者提供数据源、独立判分、日报和调度。教师学习如何识别不同的数据结构、列顺序、语言、数量单位及缺失值。账号参数和项目路径在模型之外配置。

## 重放已验证的两次教学

如需直接使用已经生成的代码，在新初始化的任务上按下列步骤操作，跳过自行请 AI 教学。两份 [策略](policies) 均来自独立会话。参见[教学与验收记录](experiment.json)和[模拟日报](../../records/reports/template.md)。

```powershell
python -B -S -m hcu teach creator examples/creator/policies/v1.py --teacher first
python -B -S -m hcu run creator --case yt-studio-flat
```

第二条命令预期返回 2。初版通过训练 5/5 和独立验收 5/5，随后在追加案例里把没有正负号的零变化误判为缺失。下面的命令保留旧案例，把这次失败和另一条缺值案例纳入训练，并加一个独立的英文界面验收案例。

```powershell
python -B -S -m hcu relearn creator --case yt-studio-unknown --holdout yt-studio-flat-en
python -B -S -m hcu teach creator examples/creator/policies/v2.py --teacher second
python -B -S -m examples.creator.export creator workspace/creator-app-v2
python -E -B -S -X utf8 workspace/creator-app-v2/daily.py --demo --out runs/creator
```

v2 通过训练 7/7、独立验收 6/6。模拟日报在 `runs/creator/demo/report.html`。三天模拟中 X 粉丝变化为 +36、−7，YouTube 为 +20、−10。模拟的最新已完成分析日订阅净增为 −8，和当前快照差值分开显示。

## 配置真实账号

复制 [配置示例](accounts.example.json) 到 `workspace/creator-accounts.json`，填入账号标识。默认忽略整个 workspace 和 runs。切勿把访问令牌放进配置、任务参数或仓库。

| 来源 | 需要什么 | 采集内容 |
| --- | --- | --- |
| X · `fxembed` | 公开用户名及数字 ID，选择该来源会将数字 ID 发给 [FxEmbed](https://github.com/FxEmbed/FxEmbed/blob/main/docs/specs/fxtwitter-openapi.json) | 核对 ID 和用户名，记录粉丝、关注和帖子总数。第三方数据可能有缓存或暂时缺失 |
| YouTube · `studio` | `UC` 开头的频道 ID，Chrome 已登录正确频道，已安装 Node 和 OpenCLI 浏览器扩展，`opencli doctor` 通过 | 从 [Studio](https://studio.youtube.com/) 信息中心读取当前订阅人数及近 28 天播放、观看小时、订阅净增。打开独立后台标签页，读取完成后释放，不导出登录凭据 |
| X · `api` | 公开用户名及环境变量 `X_BEARER_TOKEN` | 使用 [X 官方 API](https://docs.x.com/x-api/users/get-user-by-username)，可能按用量计费 |
| YouTube · `api` | 频道 ID 或 @handle 及环境变量 `YOUTUBE_API_KEY` | [公开频道统计](https://developers.google.com/youtube/data/reference/rest/v3/channels)含累计播放、视频数、订阅总数。公开订阅数按三位有效数字向下截断，变化是估计值 |
| YouTube · `api` 加授权 | 频道所有者授权，在执行环境设置 `YOUTUBE_CLIENT_ID`、`YOUTUBE_CLIENT_SECRET` 和 `YOUTUBE_REFRESH_TOKEN`，权限为 youtube.readonly 及 yt-analytics.readonly | 额外按[官方 Analytics 报表](https://developers.google.com/youtube/analytics/channel_reports)回补近 14 天已完成的新增订阅、取消订阅、播放与观看分钟，使用美国太平洋日界 |

选择真实数据来源前先和自己的后台核对账号及数值。只有明确选用 FxEmbed 时才访问该服务。接口或登录失败不会切换来源或自动填充样本。

```powershell
python -E -B -S -X utf8 workspace/creator-app-v2/daily.py --config workspace/creator-accounts.json --out runs/creator
```

日常只需保留整个导出目录、账号配置、输出目录以及相应的运行依赖。原始仓库与 AI 均可退出。

## 每日自动采集

在 Windows 当前用户下注册任务。默认按本机时间 09:00 运行，用户须已登录 Windows。使用 Studio 时请让 Chrome 和扩展保持连接。错过触发时刻后允许补跑，失败后以 15 分钟间隔最多重试两次。补跑只写实际采集日，不补造错过的历史快照。

```powershell
.\workspace\creator-app-v2\schedule.ps1 -Config .\workspace\creator-accounts.json -Out .\runs\creator -At '09:00'
Start-ScheduledTask -TaskName HCU-Creator-Daily
Get-ScheduledTaskInfo -TaskName HCU-Creator-Daily
```

- 最新日报在 `runs/creator/live/report.html`，按日归档在 `live/reports/`。运行状态写入 `live/latest.json`，历史在 `live/history.sqlite3`。模拟数据在独立目录和数据库中。
- 只有同一平台、同一账号、同一来源且对照日恰好有记录才显示日变化和七日变化。日报保留最近 14 天趋势。缺失用横线表示，真实零变化保留为 0。
- 某个平台失败时另一个平台继续采集，已有的同日数据标为上次成功值。返回 3 表示本次采集不完整，1 表示运行出错。检查 `latest.json`，网络或登录失效应先恢复连接。
- 如策略失效，使用 `python -m hcu relearn creator --failure <导出包生成的失败记录.json>` 后由 AI 重新教学。验收通过后导出至新目录，运行新目录的 `schedule.ps1` 并加 `-Update`，沿用原来的配置和输出路径。
- 暂停自动采集可执行 `Disable-ScheduledTask -TaskName HCU-Creator-Daily`。
