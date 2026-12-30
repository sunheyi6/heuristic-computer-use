"""可复现的浏览器任务。只有 task 交给策略，config 留在环境和判分器。"""

import calendar
import csv
import io
import random


def make_case(
    seed: int, kind: str, level: int, missing: bool = False, remix: bool = False
) -> tuple[dict, dict]:
    if kind not in ("lookup", "ticket", "export", "tap") or level not in (0, 1, 2):
        raise ValueError("未知任务或难度")
    rng = random.Random(seed)
    size = rng.randint(7, 11)
    ids = [f"OD-{n}" for n in rng.sample(range(1000, 10000), size + 1)]
    target = ids.pop()
    if level == 2:
        ids[0] = target + str(rng.randrange(10))
    if not missing:
        ids[1] = target
    rng.shuffle(ids)
    customers = rng.sample(list("松柏兰竹梅杏柳桃菊桂桐樱荷杉"), size)
    rows = [
        dict(
            id=uid,
            customer=f"青{customer}商贸",
            amount=rng.randint(10, 99999),
            status=rng.choice(("待处理", "已处理")),
        )
        for uid, customer in zip(ids, customers)
    ]
    fields = list(rows[0])
    if level:
        rng.shuffle(fields)
        if fields == list(rows[0]):
            fields.reverse()

    # 日期按整月偏移计算，跨年路径同时覆盖向前和向后翻页。
    year = rng.randint(2025, 2030)
    month = rng.choice((1, 12)) if level == 2 else rng.randint(3, 10)
    delta = (-1 if month <= 6 else 1) * rng.randint(1, level + 1) if level else 0
    y, m = divmod(year * 12 + month - 1 + delta, 12)
    m += 1
    day = rng.randint(1, calendar.monthrange(y, m)[1])

    # 在不相交的网格单元里随机取圆心，半径上限留出空白。
    cells = rng.sample(range(15), size)
    colors = rng.sample(range(0x102030, 0xC00000, 2), size + 1)
    color = colors.pop()
    if level == 2:
        colors[0] = color ^ 0x100001  # 近色使用奇数编码，不会和其他圆相同。
    if not missing:
        colors[1] = color
    dots = [
        dict(
            x=(cell % 5) * 88 + rng.randint(30, 58),
            y=(cell // 5) * 73 + rng.randint(26, 47),
            r=rng.randint(9, 22),
            color=f"#{rgb:06x}",
        )
        for cell, rgb in zip(cells, colors)
    ]
    task = dict(kind=kind, id=target)
    if kind == "tap":
        task = dict(kind=kind, color=f"#{color:06x}")
    if kind == "ticket":
        task.update(
            title=f"核对发票 {rng.randrange(10000, 99999)}",
            priority=rng.choice(("普通", "紧急")),
            date=f"{y:04}-{m:02}-{day:02}",
        )
    config = dict(
        task=kind,
        rows=rows,
        fields=fields,
        month=f"{year:04}-{month:02}",
        skin=("base", "alt", "contrast")[level],
        pageSize=3,
        dialog=level == 1 or (level == 2 and rng.choice((True, False))),
        compact=level > 0 and rng.choice((True, False)),
        delay=rng.randint(40, 180) if level else 0,
        canvas=dict(width=440, height=220, dots=dots),
    )
    if remix:
        # 仅在冻结后启用。重新组合交互样式，并改变页长、数据、时延和画布尺寸。
        config.update(
            skin=rng.choice(("base", "alt", "contrast")),
            compact=rng.choice((True, False)),
            delay=rng.randint(100, 300),
            pageSize=rng.choice((2, 4)),
            dialog=rng.choice((True, False)),
        )
        for row in rows:
            row["customer"] += ",北区"
        config["canvas"].update(width=540, height=290)
        for dot in dots:
            dot["x"] += 75
            dot["y"] += 50
    return task, config


def grade(task: dict, config: dict, answer: object, events: list[dict], downloads: list[bytes]) -> str | None:
    """按浏览器外部记录核对最终结果，拒绝重复写入和额外操作。"""
    kind = task["kind"]
    if kind == "tap":
        target = next((d for d in config["canvas"]["dots"] if d["color"] == task["color"]), None)
    else:
        target = next((row for row in config["rows"] if row["id"] == task["id"]), None)
    if target is None:
        return (
            None
            if answer is None and not events and not downloads
            else "目标不存在时应返回 None 且不执行副作用"
        )
    if kind == "lookup":
        if events or downloads:
            return "查询产生了额外操作"
        return None if answer == target else "返回的订单字段或值不匹配"
    if kind == "export":
        if events or len(downloads) != 1:
            return "必须仅下载一份 CSV，不能有其他操作"
        try:
            records = list(csv.reader(io.StringIO(downloads[0].decode("utf-8-sig")), strict=True))
        except (UnicodeDecodeError, csv.Error):
            return "下载文件不是有效的 UTF-8 CSV"
        fields = ["id", "customer", "amount", "status"]
        expected = [fields, [str(target[k]) for k in fields]]
        return None if records == expected else "CSV 表头或目标订单内容不匹配"
    if downloads or len(events) != 1:
        return "必须仅执行一次指定操作，不能有其他操作"
    if kind == "ticket":
        return None if events[0] == task else "工单订单号或表单内容不匹配"
    if kind != "tap":
        raise ValueError("未知任务")
    event = events[0]
    if not isinstance(event, dict) or set(event) != {"kind", "x", "y"} or event["kind"] != "tap":
        return "操作类型错误"
    x, y = event["x"], event["y"]
    if type(x) is not int or type(y) is not int:
        return "坐标必须为整数"
    if (x - target["x"]) ** 2 + (y - target["y"]) ** 2 > target["r"] ** 2:
        return "没有点中指定颜色的圆"
    return None
