import datetime
import re


def parse_board(text, limit):
    headers = list(re.finditer(
        r"(?m)^[ \t]*(?:抖音[ \t]*·?[ \t]*)?(?:全国)?热点榜\s+"
        r"(?:更新于|榜单时间)\s*[:：]?\s*"
        r"(\d{4}(?:-\d{2}-\d{2}|/\d{2}/\d{2}) \d{2}:\d{2}:\d{2})(?=\s|$)",
        text,
    ))
    if len(headers) != 1:
        return None
    updated_at = headers[0].group(1).replace("/", "-")
    try:
        datetime.datetime.fromisoformat(updated_at)
    except ValueError:
        return None

    cursor = headers[0].end()
    heat = r"(\d+(?:\.\d+)?[万亿]?\+?)(?=\s|$)"
    if text[cursor:].lstrip().startswith("第"):
        entry = re.compile(
            r"\s*第\s*(\d+)\s*名\s*[｜|]\s*([^\r\n]+?)\s*[｜|]\s*热度\s*" + heat
        )
    else:
        entry = re.compile(r"\s*(\d+)[.、．]\s*([^\r\n]+?)\s+" + heat)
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
