def act(ui, task):
    color = task['color']
    target = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    if target == (255, 255, 255):
        return None

    img = ui.canvas()
    w, h = img.size
    pixels = img.load()
    prev = [0] * (w + 1)
    best = 0
    point = None

    # 寻找目标色的最大内接正方形，点击中心，避开抗锯齿边缘。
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
