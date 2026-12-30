"""Keep daily creator snapshots separate from YouTube's reporting-day series."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

PLATFORMS = {"x": "X", "youtube": "YouTube"}
NOTE = (
    "快照按本机日期记录。只比较同一账号在前一天和七天前的快照，缺少对应数据时显示 —。"
    "净变化无法区分新增和取关。切换数据来源后从新基线开始对比。"
)
ANALYTICS_NOTE = (
    "YouTube Analytics 使用美国太平洋时间。以下为最近已返回的报告日，未完成的数据会在后续采集时补充。"
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    platform TEXT, account_id TEXT, day TEXT, name TEXT,
    followers INTEGER, following INTEGER, posts INTEGER, views INTEGER, captured TEXT,
    source TEXT, views_28d INTEGER, watch_hours_28d REAL, net_28d INTEGER,
    PRIMARY KEY (platform, account_id, day)
);
CREATE TABLE IF NOT EXISTS analytics (
    account_id TEXT, day TEXT, gained INTEGER, lost INTEGER, views INTEGER, watch_minutes INTEGER,
    PRIMARY KEY (account_id, day)
);
"""


def _date(day):
    parsed = date.fromisoformat(day)
    if parsed.isoformat() != day:
        raise ValueError("日期格式应为 YYYY-MM-DD")
    return parsed


def _read(db, platform, account, current, stale):
    day = current.isoformat()
    rows = db.execute(
        "SELECT * FROM snapshots WHERE platform=? AND account_id=? AND day BETWEEN ? AND ?",
        (platform, account, (current - timedelta(days=13)).isoformat(), day),
    )
    by_day = {row["day"]: dict(row) for row in rows}
    entry = by_day[day]
    by_day = {d: r for d, r in by_day.items() if r["source"] == entry["source"]}

    def delta(key, days):
        before = by_day.get((current - timedelta(days=days)).isoformat(), {}).get(key)
        if before is not None and entry[key] is not None:
            return entry[key] - before
        return None

    entry.update(
        stale=stale,
        approximate=platform == "youtube" and entry["source"] == "api",
        delta_1d=delta("followers", 1),
        delta_7d=delta("followers", 7),
        posts_delta_1d=delta("posts", 1),
        following_delta_1d=delta("following", 1),
        views_delta_1d=delta("views", 1),
    )
    series = []
    for n in range(13, -1, -1):
        stamp = (current - timedelta(days=n)).isoformat()
        series.append({"date": stamp, "followers": by_day.get(stamp, {}).get("followers")})
    entry["trend"] = series
    entry["daily"] = []
    if platform == "youtube":
        rows = db.execute(
            """SELECT day AS date, gained, lost, gained-lost AS net, views, watch_minutes
               FROM analytics WHERE account_id=? AND day<=? ORDER BY day DESC LIMIT 7""",
            (account, day),
        )
        entry["daily"] = [dict(row) for row in rows]
    return entry


def _collect(db, day, results, errors, demo, expected):
    current = _date(day)
    captured = day if demo else datetime.now().astimezone().isoformat()
    accounts = {}
    for result in results:
        platform = result["platform"]
        account = result["account_id"]
        if not account or platform not in PLATFORMS or platform in accounts or platform in errors:
            raise ValueError("同一批次每个平台只允许一条有效结果或一条错误")
        values = {
            "views_28d": None,
            "watch_hours_28d": None,
            "net_28d": None,
            "views": None,
            "posts": None,
            "following": None,
            "source": "api",
            **result,
            "day": day,
            "captured": captured,
        }
        db.execute(
            """INSERT INTO snapshots VALUES
               (:platform, :account_id, :day, :name, :followers, :following, :posts, :views, :captured,
                :source, :views_28d, :watch_hours_28d, :net_28d)
               ON CONFLICT(platform, account_id, day) DO UPDATE SET
               name=excluded.name, followers=excluded.followers, following=excluded.following,
               posts=excluded.posts, views=excluded.views, captured=excluded.captured, source=excluded.source,
               views_28d=excluded.views_28d,watch_hours_28d=excluded.watch_hours_28d,net_28d=excluded.net_28d""",
            values,
        )
        if platform == "youtube":
            for report in result.get("daily", []):
                if _date(report["date"]) > current:
                    raise ValueError("分析报告不能晚于采集日")
                db.execute(
                    """INSERT INTO analytics VALUES
                       (?, ?, ?, ?, ?, ?) ON CONFLICT(account_id, day) DO UPDATE SET
                       gained=excluded.gained, lost=excluded.lost,
                       views=excluded.views, watch_minutes=excluded.watch_minutes""",
                    (
                        account,
                        report["date"],
                        report["gained"],
                        report["lost"],
                        report["views"],
                        report["watch_minutes"],
                    ),
                )
        accounts[platform] = _read(db, platform, account, current, False)
    for platform in errors:
        # A failed account switch must never show the previous account's snapshot.
        previous = db.execute(
            "SELECT account_id, source FROM snapshots WHERE day=? AND platform=?", (day, platform)
        ).fetchall()
        if expected is not None:
            previous = [row for row in previous if tuple(row) == expected.get(platform)]
        if len(previous) == 1:
            accounts[platform] = _read(db, platform, previous[0]["account_id"], current, True)
    return accounts


def _num(value, change=False):
    if value is None:
        return "—"
    return f"{value:+,}" if change and value else f"{value:,}"


def _md(text):
    return re.sub(r"([\\|*_\[\]\x60~])", r"\\\1", escape(" ".join(text.splitlines())))


def _details(row):
    if row["platform"] == "x":
        return [("关注", "following"), ("帖子", "posts")]
    if row["source"] == "studio":
        return []
    return [("视频", "posts"), ("总播放", "views")]


def _note(data):
    channel = data["accounts"].get("youtube")
    note = NOTE
    if data["accounts"].get("x", {}).get("source") == "fxembed":
        note += "X 来自 FxEmbed 公开数据，可能存在缓存。"
    if channel and channel["approximate"]:
        return note + "YouTube 公开订阅数向下截断至三位有效数字，快照差值为估计，显示不变也可能有实际涨跌。"
    if channel and channel["source"] == "studio":
        return note + "YouTube Studio 订阅数按后台显示值记录，近 28 天数据单独列示。"
    return note


def _rolling(row):
    return [
        ("播放", _num(row["views_28d"])),
        ("观看小时", _num(row["watch_hours_28d"])),
        ("订阅净增", _num(row["net_28d"], True)),
    ]


def _heading(data):
    return "模拟数据 · 自媒体运营日报" if data["demo"] else "自媒体运营日报"


def _warnings(data):
    for platform, message in data["errors"].items():
        note = (
            "本次采集失败，保留同日上次成功快照"
            if platform in data["accounts"]
            else "本次采集失败，无可用快照"
        )
        yield f"{PLATFORMS[platform]} · {note}。{message}"


def _analytics(data):
    return data["accounts"].get("youtube", {}).get("daily", [])


def _columns(row):
    return [
        row["date"],
        _num(row["gained"]),
        _num(row["lost"]),
        _num(row["net"], True),
        _num(row["views"]),
        _num(row["watch_minutes"]),
    ]


def _markdown(data):
    lines = [f"# {_heading(data)} · {data['day']}", ""]
    for warning in _warnings(data):
        lines.extend([f"> {_md(warning)}", ""])
    if data["accounts"]:
        lines.extend(
            [
                "| 平台 | 账号 | 粉丝 / 订阅 | 较昨日 | 较七天前 | 其他指标（括号内为日变化） |",
                "| --- | --- | ---: | ---: | ---: | --- |",
            ]
        )
        for platform, row in data["accounts"].items():
            extra = " · ".join(
                f"{label} {_num(row[key])}（{_num(row[key + '_delta_1d'], True)}）"
                for label, key in _details(row)
            )
            if row["source"] == "studio":
                extra = "见下方近 28 天统计"
            name = _md(row["name"]) + " · " + _md(row["account_id"])
            mode = "（估计）" if row["approximate"] else ""
            lines.append(
                f"| {PLATFORMS[platform]} | {name} | {_num(row['followers'])}{mode} | "
                f"{_num(row['delta_1d'], True)} | {_num(row['delta_7d'], True)} | {extra} |"
            )
    lines.extend(["", _note(data), ""])
    channel = data["accounts"].get("youtube", {})
    if channel.get("source") == "studio":
        lines.extend(
            ["## YouTube Studio · 近 28 天", "", "　".join(f"{k} {v}" for k, v in _rolling(channel)), ""]
        )
    if channel and (channel["source"] != "studio" or _analytics(data)):
        lines.extend(["## YouTube 订阅与播放", ""])
        if reports := _analytics(data):
            lines.extend(
                [
                    ANALYTICS_NOTE,
                    "",
                    "| 报告日 | 新增 | 取消 | 净增 | 播放 | 观看分钟 |",
                    "| --- | ---: | ---: | ---: | ---: | ---: |",
                ]
            )
            lines.extend("| " + " | ".join(_columns(row)) + " |" for row in reports)
        else:
            lines.append("暂无已授权的每日分析数据。")
    return "\n".join(lines) + "\n"


def _chart(series):
    existing = [p for p in series if p["followers"] is not None]
    if not existing:
        return '<div class="empty">本期未提供粉丝快照</div>'
    if len(existing) < 2:
        return '<div class="empty">已记录首个快照，下一次跨日采集后显示趋势</div>'
    series = series[series.index(existing[0]) :]
    values = [p["followers"] for p in existing]
    low, high = min(values), max(values)
    elements = ['<svg viewBox="0 0 400 94" role="img" aria-label="最近十四天粉丝快照趋势">']
    for y in (12, 47, 82):
        elements.append(f'<path d="M8 {y} H392" stroke="#e7ebf0" stroke-dasharray="4 4"/>')
    previous = None
    for index, point in enumerate(series):
        count = point["followers"]
        if count is None:
            previous = None
            continue
        x = 8 + index * 384 / (len(series) - 1)
        y = 47 if high == low else 82 - 70 * (count - low) / (high - low)
        pos = f"{x:.1f} {y:.1f}"
        if previous:
            elements.append(f'<path d="M{previous} L{pos}" stroke="currentColor" stroke-width="2.6"/>')
        elements.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="currentColor" '
            f'stroke="white" stroke-width="1.5"><title>{point["date"]} · {_num(count)}</title></circle>'
        )
        previous = pos
    elements.append(
        f'</svg><small class="axis"><span>{series[0]["date"][5:]}</span>'
        f"<span>范围 {_num(low)} – {_num(high)}</span><span>{series[-1]['date'][5:]}</span></small>"
    )
    return "".join(elements)


def _change(value):
    cls = "up" if value and value > 0 else "down" if value else ""
    return f'<strong class="{cls}">{_num(value, True)}</strong>'


def _card(row):
    platform = row["platform"]
    if row["stale"]:
        label = "上次成功快照"
    elif row["captured"] == row["day"]:
        label = "示例快照"
    else:
        label = f"采集于 {row['captured'][11:19]}"
    details = "".join(
        f"<div>{text}<b>{_num(row[key])}</b><small>较昨日 {_change(row[key + '_delta_1d'])}</small></div>"
        for text, key in _details(row)
    )
    metric = "粉丝数" if platform == "x" else ("订阅数 · 约值" if row["approximate"] else "订阅数")
    if row["source"] == "studio":
        details += (
            '<section class="rolling"><small>近 28 天</small>'
            + "".join(f"<div>{key}<b>{value}</b></div>" for key, value in _rolling(row))
            + "</section>"
        )
    source = {"studio": "YouTube Studio", "profile": "X 主页", "fxembed": "X · FxEmbed"}.get(
        row["source"], PLATFORMS[platform]
    )
    return f"""<article class="{platform}">
      <header><b>{source}</b><small>{label}</small></header>
      <h2>{escape(row["name"])}</h2><small>{escape(row["account_id"])}</small>
      <p class="total">{_num(row["followers"])} <small>{metric}</small></p>
      <section>较昨日 {_change(row["delta_1d"])}　较七天前 {_change(row["delta_7d"])}</section>
      <figure>{_chart(row["trend"])}</figure>
      <footer>{details}</footer>
    </article>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f5f9;color:#172538;font:15px/1.55 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1040px;margin:auto;padding:42px 24px}.badges{display:flex;gap:8px}header,.axis{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
h1{font-size:30px;margin:6px 0}time,small,aside,section,footer{color:#58677b}small,aside{font-size:13px}
em{font-style:normal;font-weight:650;color:#22665d;background:#d8eee9;border-radius:6px;padding:6px 12px}
em.demo,em.partial,em.unavailable,.alert{color:#884013;background:#ffedce}.alert{padding:14px 18px;border-radius:10px;overflow-wrap:anywhere}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:18px;margin:22px 0 16px}
article,.table{background:white;border:1px solid #e2e7ee;border-radius:18px;padding:24px;min-width:0}
article{--accent:#3363c8}.youtube{--accent:#bc374b}article header b{color:var(--accent)}
h2{font-size:19px;line-height:1.45;margin:18px 0 2px;overflow-wrap:anywhere}
article small{overflow-wrap:anywhere}.total{font-size:clamp(32px,4vw,46px);font-weight:700;letter-spacing:-1px;margin:12px 0 0}
.total small{font-weight:500;letter-spacing:0}.up{color:#09775b}.down{color:#bd3540}strong{font-weight:650}
figure{color:var(--accent);margin:14px 0}.empty{text-align:center;color:#758397;padding:45px 0;font-size:13px}
svg{display:block;width:100%;max-height:130px}.axis{font-size:12px}
footer{display:grid;grid-template-columns:1fr 1fr;gap:12px;border-top:1px solid #e8ebf2;padding-top:15px}
.rolling{grid-column:1/-1;display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;background:#f4f7fb;border-radius:10px;padding:12px;font-size:14px}.rolling small{grid-column:1/-1}footer b{display:block;color:#172538;font-size:20px;overflow-wrap:anywhere}.table{margin-top:24px;overflow:auto}
.table h2{margin:0 0 8px}table{border-collapse:collapse;white-space:nowrap;width:100%;text-align:right;margin-top:18px}
th,td{border-bottom:1px solid #e8ebf2;padding:10px}th{font-weight:500;font-size:13px;background:#f4f7fb;color:#58677b}
th:first-child,td:first-child{text-align:left}tbody tr:first-child{font-weight:650}
@media(max-width:540px){main{padding:20px 14px}article,.table{padding:18px}h1{font-size:25px}}
@media screen and (max-width:640px){
table,tbody{display:block;white-space:normal}thead{display:none}
tbody tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;padding:14px 0;border-top:1px solid #e2e7ee}
td{border:none;padding:0;overflow-wrap:anywhere;text-align:left}td:first-child{grid-column:1/-1}
td:not(:first-child)::before{content:attr(data-col);display:block;font:13px system-ui;color:#58677b}}
@media print{body{background:white}main{padding:8px}article,.table{break-inside:avoid}}
"""


def _html(data):
    cards = "".join(_card(row) for row in data["accounts"].values())
    alerts = "".join(f'<p class="alert">{escape(warning)}</p>' for warning in _warnings(data))
    analytics = ""
    channel = data["accounts"].get("youtube")
    if channel and (channel["source"] != "studio" or _analytics(data)):
        body = "<aside>暂无已授权的每日分析数据。</aside>"
        if reports := _analytics(data):
            labels = ["报告日", "新增订阅", "取消订阅", "净增", "播放", "观看分钟"]
            header = "".join(f"<th>{label}</th>" for label in labels)
            rows = "".join(
                "<tr>"
                + "".join(
                    f'<td data-col="{label}">{value}</td>' for label, value in zip(labels, _columns(row))
                )
                + "</tr>"
                for row in reports
            )
            body = f"""<aside>{ANALYTICS_NOTE}</aside><table><thead><tr>
                {header}
                </tr></thead><tbody>{rows}</tbody></table>"""
        analytics = f'<div class="table"><h2>YouTube 订阅与播放</h2>{body}</div>'
    marker = '<em class="demo">模拟数据</em>' if data["demo"] else ""
    status = {"ok": "采集完成", "partial": "部分采集失败", "unavailable": "采集未完成"}[data["status"]]
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
      <meta name="viewport" content="width=device-width,initial-scale=1">
      <title>{_heading(data)} · {data["day"]}</title><style>{STYLE}</style></head>
      <body><main><header><div><time>{data["day"]} · 本机日期</time><h1>自媒体运营日报</h1></div>
      <div class="badges">{marker}<em class="{data["status"]}">{status}</em></div></header>{alerts}
      <div class="grid">{cards}</div><aside>{_note(data)}</aside>{analytics}</main></body></html>"""


def record_day(
    root: Path, day: str, results: list[dict], errors: dict[str, str], *, demo: bool, expected=None
) -> dict:
    """Store one batch. Keep failed inputs distinct from a valid zero-valued observation."""
    _date(day)
    root = Path(root)
    reports = root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    database = root / ("demo.sqlite3" if demo else "history.sqlite3")
    with closing(sqlite3.connect(database, timeout=20)) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        with db:
            accounts = _collect(db, day, results, errors, demo, expected)
    paths = {
        "database": str(database),
        "html": str(reports / f"{day}.html"),
        "markdown": str(reports / f"{day}.md"),
        "json": str(reports / f"{day}.json"),
    }
    status = "unavailable" if not results else "partial" if errors else "ok"
    data = dict(day=day, demo=demo, status=status, accounts=accounts, errors=errors, **paths)
    for key, content in (
        ("markdown", _markdown(data)),
        ("html", _html(data)),
        ("json", json.dumps(data, ensure_ascii=False, indent=2) + "\n"),
    ):
        destination = Path(paths[key])
        pending = destination.with_suffix(destination.suffix + ".tmp")
        pending.write_text(content, encoding="utf-8", newline="\n")
        pending.replace(destination)
    return data
