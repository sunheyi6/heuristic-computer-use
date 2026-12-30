import re
import datetime


RANK = re.compile(r"^#?([1-9]\d*)(?:[.．、)）](?!\d)\s*|\s+|$)(.*)$")
STAMP = re.compile(
    r"(?<!\d)(\d{4})\s*[-./年]\s*(\d{1,2})\s*[-./月]\s*(\d{1,2})"
    r"(?:\s*日\s*|\s+|T)(\d{1,2})\s*[:：]\s*(\d{2})\s*[:：]\s*(\d{2})(?!\d)"
)
HEAT = re.compile(
    r"(?:🔥\s*)?(?:热度值?\s*[:：]?\s*)?"
    r"((?:\d+(?:,\d{3})*(?:\.\d+)?\s*[万亿千wWkK]|\d{5,}|\d{1,3}(?:,\d{3})+)\+?)"
    r"(?:\s*(?:热度值?|人在搜|人正在搜|人围观))?$"
)
VERIFY = re.compile(
    r"安全验证|访问验证|验证中心|请完成.{0,8}验证|请.{0,8}拖动滑块|"
    r"验证后继续|请先验证|人机验证|访问过于频繁|异常访问|captcha",
    re.I,
)
BADGES = {"新", "热", "爆", "沸", "独家", "首发", "推荐", "荐"}


def parse_time(header, body):
    matches = list(STAMP.finditer(header))
    if not matches:
        matches = [
            m for m in STAMP.finditer(body)
            if re.search(r"(?:更新于|更新时间|榜单时间|更新)\s*[:：]?\s*$",
                         body[max(0, m.start() - 20):m.start()])
            or re.match(r"\s*更新", body[m.end():m.end() + 10])
        ]

    values = set()
    for m in matches:
        try:
            dt = datetime.datetime(*map(int, m.groups()))
        except ValueError:
            return None
        values.add(dt.strftime("%Y-%m-%d %H:%M:%S"))

    return next(iter(values)) if len(values) == 1 else None


def parse_page(title, body, limit):
    lines = [s.strip() for s in body.splitlines() if s.strip()]
    first = None
    for i, line in enumerate(lines):
        m = RANK.fullmatch(line)
        if m and m.group(1) == "1":
            first = i
            break

    if first is None:
        return None

    header = "\n".join(lines[:first])
    heading = re.sub(r"\s+", "", title + "\n" + header)
    if not re.search(r"热点榜|热搜榜|热点排行|抖音热榜|抖音热点|综合热点", heading):
        return None
    if "抖音" not in heading and not ("全国" in heading and "综合" in heading):
        return None
    if "全国" not in heading and re.search(r"同城榜|本地榜|城市榜|地区[:：]", heading):
        return None
    if "综合" not in heading and re.search(r"娱乐榜|体育榜|财经榜|上升榜|明星榜", heading):
        return None

    updated_at = parse_time(header, body)
    if updated_at is None:
        return None

    rows = []
    i = first
    for expected in range(1, limit + 1):
        while i < len(lines) and lines[i] in BADGES:
            i += 1
        if i >= len(lines):
            return None

        m = RANK.fullmatch(lines[i])
        if not m or m.group(1) != str(expected):
            return None

        name = m.group(2).strip()
        i += 1
        while not name or name in BADGES:
            if i >= len(lines):
                return None
            name = lines[i]
            i += 1

        j = i
        while j < len(lines) and lines[j] in BADGES:
            j += 1
        if j < len(lines) and lines[j] in {"热度", "热度值", "🔥"}:
            j += 1

        heat_match = HEAT.fullmatch(lines[j]) if j < len(lines) else None
        if heat_match:
            heat = heat_match.group(1)
            i = j + 1
        else:
            heat_match = HEAT.search(name)
            if not heat_match or heat_match.start() == 0:
                return None
            pos = heat_match.start()
            if not name[pos - 1].isspace() and not name[pos:].startswith(("热度", "🔥")):
                return None
            heat = heat_match.group(1)
            name = name[:pos].rstrip()
            name = re.sub(r"\s+(?:新|热|爆|沸|独家|首发)$", "", name).rstrip()

        if not name or name in BADGES or HEAT.fullmatch(name):
            return None
        rows.append({"rank": expected, "title": name, "heat": heat})

    return {"updated_at": updated_at, "rows": rows}


def act(ui, task):
    limit = task["limit"]
    if not isinstance(limit, int) or limit < 1:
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
