import datetime
import re


def parse_board(text, limit):
    header = re.search(
        r"(?m)^[ \t]*(?:抖音)?(?:全国)?热点榜\s+更新于\s*[:：]?\s*"
        r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?=\s|$)",
        text,
    )
    if not header:
        return None
    updated_at = header.group(1)
    try:
        datetime.datetime.fromisoformat(updated_at)
    except ValueError:
        return None

    entry = re.compile(
        r"\s*(\d+)[.、．]\s*([^\r\n]+?)\s+"
        r"(\d+(?:\.\d+)?[万亿]?\+?)(?=\s|$)"
    )
    cursor = header.end()
    rows = []
    for rank in range(1, limit + 1):
        match = entry.match(text, cursor)
        if not match or int(match.group(1)) != rank:
            return None
        title = match.group(2).strip()
        if not title:
            return None
        rows.append({"rank": rank, "title": title, "heat": match.group(3)})
        cursor = match.end()
    return {"updated_at": updated_at, "rows": rows}


def act(ui, task):
    for attempt in range(9):
        if attempt:
            ui.wait(400)
        view = ui.view()
        text = view["text"]
        if re.search(r"安全验证|滑块验证|完成验证|访问验证|验证码|人机验证", text):
            return None
        if "抖音" in view["title"]:
            result = parse_board(text, task["limit"])
            if result is not None:
                return result
    return None
