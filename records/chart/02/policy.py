import datetime
import re


VERIFY = re.compile(
    r"安全验证|访问验证|验证中心|人机验证|请完成.{0,8}验证|"
    r"请.{0,8}拖动滑块|验证后继续|请先验证|访问过于频繁|异常访问|captcha",
    re.I,
)
STAMP = re.compile(
    r"更新于\s*[:：]\s*(\d{4})-(\d{2})-(\d{2})\s+"
    r"(\d{2}):(\d{2}):(\d{2})"
)
RANK = re.compile(r"([1-9]\d*)[.．]")
HEAT = re.compile(r"(?:\d+(?:\.\d+)?[万亿]|\d{5,})\+?")
OTHER_BOARD = re.compile(
    r"同城榜|本地榜|城市榜|地区榜|娱乐榜|体育榜|财经榜|上升榜|明星榜"
)


def parse_page(title, body, limit):
    if "抖音热点榜" not in title:
        return None

    lines = [line.strip() for line in body.splitlines() if line.strip()]
    stamps = [
        (i, match)
        for i, line in enumerate(lines)
        if (match := STAMP.fullmatch(line))
    ]
    if len(stamps) != 1:
        return None

    index, match = stamps[0]
    if index == 0 or lines[index - 1] not in {
        "热点榜", "抖音热点榜", "全国综合热点榜"
    }:
        return None

    header = "\n".join(lines[:index])
    if OTHER_BOARD.search(title + "\n" + header):
        return None
    if any(RANK.fullmatch(line) for line in lines[:index]):
        return None

    try:
        dt = datetime.datetime(*map(int, match.groups()))
    except ValueError:
        return None

    updated_at = (
        f"{dt.year:04d}-{dt.month:02d}-{dt.day:02d} "
        f"{dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}"
    )

    start = index + 1
    if len(lines) - start < limit * 3:
        return None

    rows = []
    for expected in range(1, limit + 1):
        i = start + (expected - 1) * 3
        rank_text, name, heat = lines[i:i + 3]

        rank_match = RANK.fullmatch(rank_text)
        if not rank_match or rank_match.group(1) != str(expected):
            return None
        if RANK.fullmatch(name) or HEAT.fullmatch(name):
            return None
        if not HEAT.fullmatch(heat):
            return None

        rows.append({
            "rank": expected,
            "title": name,
            "heat": heat,
        })

    return {"updated_at": updated_at, "rows": rows}


def act(ui, task):
    limit = task.get("limit")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        return None

    previous = None
    for attempt in range(13):
        page = ui.view()
        title = page.get("title") or ""
        body = page.get("text") or ""

        if VERIFY.search(title + "\n" + body):
            return None

        current = (title, body)
        if body and current != previous:
            result = parse_page(title, body, limit)
            if result is not None:
                return result
            previous = current

        if attempt < 12:
            ui.wait(500)

    return None
