import re
import datetime


def tap_color(ui, color):
    rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    if rgb == (255, 255, 255):
        return None
    img = ui.canvas()
    w, h = img.size
    pixels = img.load()
    # 取最长同色水平线段的中点，避开圆的边缘。
    best = 0
    for y in range(h):
        run = 0
        for x in range(w):
            run = run + 1 if pixels[x, y] == rgb else 0
            if run > best:
                best, point = run, (x - run // 2, y)
    if best:
        ui.tap(*point)


def act(ui, task):
    kind, oid = task['kind'], task.get('id', '')
    if kind != 'tap' and (not oid or kind not in ('lookup', 'export', 'ticket')):
        return None

    def norm(s):
        return re.sub(r'\s+', '', s or '').lower()

    def find(pattern, pool=None):
        return next((c for c in (active if pool is None else pool)
                     if re.fullmatch(pattern, norm(c['name']))), None)

    def field(row, pattern):
        return next((v for k, v in row.items() if re.fullmatch(pattern, k)), '')

    ids = r'订单(?:号|编号|编码|id)|单号|单据编号'
    phase, previous, last_month = 'list', None, None
    searched = opened = False
    for _ in range(34):
        page = ui.view()
        text, tables = page['text'], page['tables']
        active = [c for c in page['controls'] if not c['disabled']]
        inputs = [c for c in active if c['role'] in ('textbox', 'searchbox', 'input', 'textarea')]
        update = '工作台已更新' in text
        close = find(r'关闭|我?知道了') or (update and find(r'继续(?:使用)?|进入工作台'))
        busy = re.search(r'加载中|查询中|处理中|提交中|正在加载|请稍候', text)

        if phase == 'list' and close and (update or len(active) == 1):
            button = close
        elif busy or (phase == 'list' and previous == tables):
            ui.wait(150)
            continue
        elif kind == 'tap':
            return tap_color(ui, task['color'])
        elif phase == 'list':
            rows = (dict(zip(map(norm, t[0]), map(str.strip, r)))
                    for t in tables if t for r in t[1:])
            record = next((r for r in rows if field(r, ids) == oid), None)
            if not record:
                box = find(r'.*(?:' + ids + r').*', inputs)
                query = box and not searched and find(r'查询|搜索|查找|检索|筛选|查询订单|搜索订单')
                if query and box['value'] != oid:
                    ui.fill(box['ref'], oid)
                    continue
                button = query or find(r'下一页|下页|下一頁|next|›|>')
                previous, searched = tables, True
            elif kind == 'lookup':
                customer = field(record, r'客户|客户名|客户名称|顾客|顾客名称')
                status = field(record, r'状态|订单状态|处理状态')
                amount = field(record, r'(?:订单|总|应付)?金额(?:[（(]元[）)])?')
                number = re.fullmatch(r'([+-]?\d+)(?:\.0+)?', re.sub(r'[,，￥¥元\s]', '', amount))
                if customer and status and number:
                    return dict(id=oid, customer=customer, amount=int(number[1]), status=status)
                return None
            else:
                related = [c for c in active if oid in c['row'].split()]
                if kind == 'export':
                    button = find(r'(?:下载|导出)(?:订单)?(?:csv|表格)|csv(?:下载|导出)', related)
                    phase = 'confirm'
                else:
                    button = find(r'(?:新建|创建|新增|发起|添加)工单', related)
                    phase = 'title'
        elif phase == 'title':
            title = find(r'.*(?:标题|主题).*', inputs)
            if not title:
                ui.wait(120)
                continue
            phase = 'priority'
            if title['value'] != task['title']:
                ui.fill(title['ref'], task['title'])
            continue
        elif phase == 'priority':
            value = task['priority']
            choices = [c for c in active if value in c['options']]
            select = find(r'.*(?:优先|等级|级别).*', choices) or next(iter(choices), None)
            phase = 'date'
            if select:
                if select['value'] != value:
                    ui.select(select['ref'], value)
                continue
            button = find(re.escape(norm(value)))
        elif phase == 'date':
            date = datetime.date.fromisoformat(task['date'])
            y, m, d = date.year, date.month, date.day
            box = find(r'.*(?:日期|截止日|到期日|期限|日历|截止时间).*')
            exact = find(rf'(?:选择)?{y}[年./-]0?{m}[月./-]0?{d}日?',
                         (c for c in active if c['role'] in ('button', 'gridcell', 'link')))
            heading = re.search(r'(?<!\d)(\d{4})\s*[年./-]\s*(\d{1,2})(?!\d|\s*[-/.]\d|\s*月\s*\d+日)', text)
            current = int(heading[1]) * 12 + int(heading[2]) if heading else None
            target = y * 12 + m
            prev = find(r'.*(?:上一?个?月|前一个月).*|[<‹〈◀←]')
            nxt = find(r'.*(?:下一?个?月|后一个月).*|[>›〉▶→]')
            if box and box['value'] == task['date']:
                phase = 'submit'
                continue
            if exact or current == target:
                button = exact or find(rf'(?:0?{m}月)?0?{d}日?')
                phase = 'submit'
            elif current is not None:
                if current == last_month:
                    ui.wait(120)
                    continue
                button, last_month = (nxt if target > current else prev), current
            elif box and (box['role'] == 'date' or (opened and box in inputs and not prev and not nxt)):
                ui.fill(box['ref'], task['date'])
                phase = 'submit'
                continue
            else:
                button, opened = (None if opened else box), True
        elif phase == 'submit':
            button = find(r'确认日期|确定日期|完成选择|选定日期')
            if not button:
                button = find(r'(?:确认)?(?:提交|创建|保存|添加)(?:工单)?|确定|确认',
                              (c for c in active if oid not in c['row'].split()))
                phase = 'confirm'
        else:
            if re.search(r'成功|已创建|已下载|已提交|已导出', text):
                return None
            confirm = find(r'确认|确定|确认(?:下载|导出|创建|提交|添加)(?:csv|表格|工单)?')
            if confirm and re.search(r'是否|请确认|确认.*[？?]|确定要', text):
                ui.click(confirm['ref'])
            return None

        if not button:
            return None
        ui.click(button['ref'])
    return None
