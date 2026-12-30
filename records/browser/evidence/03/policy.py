import re
import datetime


def tap_color(ui, color):
    target = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    if target == (255, 255, 255):
        return None

    img = ui.canvas()
    w, h = img.size
    pixels = img.load()
    prev = [0] * (w + 1)
    best = 0
    point = None

    # 最大内接正方形的中心远离圆的抗锯齿边缘。
    for y in range(h):
        curr = [0] * (w + 1)
        for x in range(w):
            if pixels[x, y] == target:
                side = 1 + min(prev[x], prev[x + 1], curr[x])
                curr[x + 1] = side
                if side > best:
                    best = side
                    point = (x - side // 2, y - side // 2)
        prev = curr

    if point is not None:
        ui.tap(*point)
    return None


def act(ui, task):
    kind = task['kind']
    if kind not in ('tap', 'lookup', 'export', 'ticket'):
        return None

    oid = task.get('id', '')
    if kind != 'tap' and not oid:
        return None

    if kind == 'ticket':
        date = datetime.date.fromisoformat(task['date'])
        year, month, day = date.year, date.month, date.day

    def norm(s):
        return re.sub(r'\s+', '', s or '').lower()

    def find(pattern, order=None):
        return next((c for c in active
                     if re.fullmatch(pattern, norm(c['name']))
                     and (order is None or order in c['row'].split())), None)

    def field(record, pattern):
        return next((v for k, v in record.items()
                     if re.fullmatch(pattern, k)), '')

    phase = 'list'
    searched = typed = False
    titled = prioritized = picked = opened = False
    previous = None
    last_month = None
    waits = 0
    id_pattern = r'订单(?:号|编号|编码|id)|单号|单据编号'

    # 每轮重新读取控件，避免页面变化后继续使用旧引用。
    for _ in range(34):
        page = ui.view()
        text = page['text']
        active = [c for c in page['controls'] if not c['disabled']]

        # 更新提示也可能使用“继续”按钮，须先解除画布和订单页遮挡。
        if phase == 'list':
            close = find(r'关闭|我知道了|知道了')
            if '工作台已更新' in text:
                close = close or find(r'继续|继续使用|进入工作台')
            if close and (len(active) == 1 or '工作台已更新' in text):
                ui.click(close['ref'])
                continue

        if re.search(r'加载中|查询中|处理中|提交中|正在加载|请稍候', text):
            if waits >= 6:
                return None
            waits += 1
            ui.wait(150)
            continue

        if kind == 'tap':
            return tap_color(ui, task['color'])

        if phase == 'done':
            return None

        if phase == 'confirm':
            if re.search(r'成功|已创建|已下载|已提交|已导出', text):
                return None
            confirm = find(
                r'确认|确定|确认(?:下载|导出|创建|提交|添加)(?:csv|表格|工单)?'
            )
            if confirm and re.search(r'是否|请确认|确认.*[？?]|确定要', text):
                ui.click(confirm['ref'])
                phase = 'done'
                continue
            return None

        if phase == 'list':
            record = None
            for table in page['tables']:
                if not table:
                    continue
                headers = [norm(s) for s in table[0]]
                for row in table[1:]:
                    item = dict(zip(headers, (s.strip() for s in row)))
                    if field(item, id_pattern) == oid:
                        record = item
                        break
                if record is not None:
                    break

            if record is None:
                if previous is not None and previous == page['tables']:
                    if waits >= 5:
                        return None
                    waits += 1
                    ui.wait(120)
                    continue

                waits = 0
                box = next((c for c in active
                            if c['role'] in ('textbox', 'searchbox', 'input')
                            and re.search(id_pattern, norm(c['name']))), None)
                query = find(r'查询|搜索|查找|检索|筛选|查询订单|搜索订单')

                if box and query and not searched:
                    if not typed and box['value'] != oid:
                        ui.fill(box['ref'], oid)
                        typed = True
                        continue
                    previous = page['tables']
                    searched = True
                    ui.click(query['ref'])
                    continue

                nxt = find(r'下一页|下页|下一頁|next|›|>')
                if nxt:
                    previous = page['tables']
                    ui.click(nxt['ref'])
                    continue
                return None

            if kind == 'lookup':
                customer = field(record, r'客户|客户名|客户名称|顾客|顾客名称')
                status = field(record, r'状态|订单状态|处理状态')
                amount = field(record, r'(?:订单|总|应付)?金额(?:[（(]元[）)])?')
                amount = re.sub(r'[,，￥¥元\s]', '', amount)
                number = re.fullmatch(r'([+-]?\d+)(?:\.0+)?', amount)
                if customer and status and number:
                    return dict(id=oid, customer=customer,
                                amount=int(number.group(1)), status=status)
                return None

            # 行内操作存在同义名称，始终要求订单号完整匹配。
            if kind == 'export':
                button = find(
                    r'(?:下载|导出)(?:订单)?(?:csv|表格)|csv(?:下载|导出)', oid
                )
            else:
                button = find(r'(?:新建|创建|新增|发起|添加)工单', oid)
            if not button:
                return None

            ui.click(button['ref'])
            phase = 'confirm' if kind == 'export' else 'form'
            waits = 0
            continue

        if not titled:
            title = next((c for c in active
                          if re.search(r'标题|主题', c['name'])
                          and c['role'] in ('textbox', 'input', 'textarea')), None)
            if not title:
                if waits >= 5:
                    return None
                waits += 1
                ui.wait(120)
                continue
            titled = True
            if title['value'] != task['title']:
                ui.fill(title['ref'], task['title'])
                continue

        if not prioritized:
            priority = task['priority']
            select = next((c for c in active
                           if priority in c['options']
                           and re.search(r'优先|等级|级别', c['name'])), None)
            if not select:
                select = next((c for c in active if priority in c['options']), None)
            if select:
                prioritized = True
                if select['value'] != priority:
                    ui.select(select['ref'], priority)
                    continue
            else:
                option = find(re.escape(norm(priority)))
                if not option:
                    return None
                prioritized = True
                ui.click(option['ref'])
                continue

        if not picked:
            date_field = find(r'.*(?:日期|截止日|到期日|期限|日历|截止时间).*')
            if date_field and date_field['value'] == task['date']:
                picked = True
            else:
                exact = find(
                    rf'(?:选择)?{year}(?:年|[-/.])0?{month}(?:月|[-/.])0?{day}日?'
                )
                if exact and exact['role'] in ('button', 'gridcell', 'link'):
                    picked = True
                    ui.click(exact['ref'])
                    continue

                prev_month = find(r'.*(?:上(?:一)?个?月|前一个月).*|[<‹〈◀←]')
                next_month = find(r'.*(?:下(?:一)?个?月|后一个月).*|[>›〉▶→]')
                heading = re.search(
                    r'(?<!\d)(\d{4})\s*(?:年\s*(\d{1,2})\s*月(?!\s*\d+日)'
                    r'|[-/.]\s*(\d{1,2})(?!\d|\s*[-/.]\d))', text
                )

                if heading:
                    current = int(heading.group(1)) * 12 + int(
                        heading.group(2) or heading.group(3))
                    delta = year * 12 + month - current
                    if delta:
                        move = next_month if delta > 0 else prev_month
                        if not move:
                            return None
                        if current == last_month:
                            if waits >= 5:
                                return None
                            waits += 1
                            ui.wait(120)
                            continue
                        last_month = current
                        waits = 0
                        ui.click(move['ref'])
                        continue

                    target_day = find(rf'(?:0?{month}月)?0?{day}日?')
                    if target_day:
                        picked = True
                        ui.click(target_day['ref'])
                        continue

                if not opened and date_field:
                    opened = True
                    if date_field['role'] == 'date':
                        ui.fill(date_field['ref'], task['date'])
                        picked = True
                    else:
                        ui.click(date_field['ref'])
                    continue

                if opened and date_field and date_field['role'] in ('textbox', 'input'):
                    if not prev_month and not next_month:
                        ui.fill(date_field['ref'], task['date'])
                        picked = True
                        continue
                return None

        date_confirm = find(r'确认日期|确定日期|完成选择|选定日期')
        if date_confirm:
            ui.click(date_confirm['ref'])
            continue

        submit = next((c for c in active
                       if re.fullmatch(
                           r'(?:确认)?(?:提交|创建|保存|添加)(?:工单)?|确定|确认',
                           norm(c['name']))
                       and oid not in c['row'].split()), None)
        if not submit:
            return None
        ui.click(submit['ref'])
        phase = 'confirm'

    return None
