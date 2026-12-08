# -*- coding: utf-8 -*-
"""
生成巨逸钣金插件命令图标（8位调色板BMP，品红=透明底）

IconList      = 按钮条带图：strip_20/32/40.bmp（3个按钮横向排布，60x20 / 96x32 / 120x40）
MainIconList  = 选项卡单图标：main_20/32/40.bmp
尺寸取自官方允许列表 {20, 32, 40}，两列数组顺序必须一致。
"""
import struct
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build", "pkg", "icons")

# 调色板（索引固定）
PAL = [
    (255, 0, 255),    # 0 品红 = 透明底
    (255, 255, 255),  # 1 白
    (12, 68, 124),    # 2 深蓝（选项卡底色）
    (24, 95, 165),    # 3 蓝（按钮1）
    (15, 110, 86),    # 4 青（按钮2）
    (186, 117, 23),   # 5 琥珀（按钮3）
    (44, 44, 42),     # 6 描边深灰
]
MAGENTA, WHITE, NAVY, BLUE, TEAL, AMBER, EDGE = range(7)


def rounded(x, y, s, m, rad):
    """点 (x,y) 是否在圆角矩形内部（cell 尺寸 s，边距 m，圆角 rad）"""
    ix, iy = x - m, y - m
    w = h = s - 2 * m
    if ix < 0 or iy < 0 or ix >= w or iy >= h:
        return False
    dx = min(ix, w - 1 - ix)
    dy = min(iy, h - 1 - iy)
    if dx >= rad or dy >= rad:
        return True
    ddx, ddy = rad - dx, rad - dy
    return ddx * ddx + ddy * ddy <= rad * rad


def glyph_index(button, cx, cy, s):
    """按钮中心图形：0圆 1方 2菱"""
    dx, dy = cx - (s // 2), cy - (s // 2)
    r = int(s * 0.20)
    if button == 0:
        return WHITE if dx * dx + dy * dy <= r * r else -1
    if button == 1:
        return WHITE if abs(dx) <= r and abs(dy) <= r else -1
    return WHITE if abs(dx) + abs(dy) <= r else -1


def draw_cell(buf, x0, body_color, s):
    """在条带缓冲中绘制一个按钮 cell，起点横坐标 x0"""
    m = max(1, s // 12)
    rad = int(s * 0.24)
    for y in range(s):
        for x in range(s):
            px = x0 + x
            idx = MAGENTA
            if rounded(x, y, s, m, rad):
                idx = body_color
                if x <= m or y <= m or x >= s - 1 - m or y >= s - 1 - m:
                    idx = EDGE  # 描边
                else:
                    g = glyph_index({BLUE: 0, TEAL: 1, AMBER: 2}.get(body_color, 0), x, y, s)
                    if g >= 0:
                        idx = g
            buf[y][px] = idx


def write_bmp(path, w, h, buf):
    """8位调色板BMP，自底向上。

    注意：位深 8 时调色板必须是完整 256 项（1024 字节）。
    只写实际用到的前几项会导致 bfOffBits 与真实数据位置错位，
    文件头看似合法、像素数据实际全部错位 —— 这类缺陷必须靠
    "文件长度 >= 偏移 + 行宽×高" 才能检出。
    """
    stride = (w + 3) // 4 * 4
    data_size = stride * h
    offset = 14 + 40 + 256 * 4
    size = offset + data_size

    # 像素索引越界自检：越界索引会指向未定义的调色板项
    used = max(max(row) for row in buf)
    if used >= len(PAL):
        raise ValueError("像素索引 %d 超出已定义调色板 %d 项" % (used, len(PAL)))

    # 补齐到 256 项，未定义项填黑（便于肉眼发现异常）
    full_pal = list(PAL) + [(0, 0, 0)] * (256 - len(PAL))
    assert len(full_pal) == 256

    hdr = struct.pack("<2sIHHI", b"BM", size, 0, 0, offset)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 8, 0, data_size, 0, 0, 256, 0)
    pal = b"".join(struct.pack("<BBBB", b, g, r, 0) for (r, g, b) in full_pal)
    assert len(pal) == 1024
    rows = bytearray()
    for y in range(h - 1, -1, -1):  # 自底向上
        row = bytearray(buf[y])
        row.extend(b"\x00" * (stride - w))
        rows.extend(row)
    assert len(rows) == data_size
    with open(path, "wb") as f:
        f.write(hdr + info + pal + bytes(rows))


def make_strip(size, path):
    """条带：3 个按钮横向排布"""
    n = 3
    w = size * n
    buf = [[MAGENTA] * w for _ in range(size)]
    for i, color in enumerate((BLUE, TEAL, AMBER)):
        draw_cell(buf, i * size, color, size)
    write_bmp(path, w, size, buf)


def make_main(size, path):
    """选项卡单图标：深蓝圆角方块 + 白色圆环"""
    buf = [[MAGENTA] * size for _ in range(size)]
    m = max(1, size // 10)
    rad = int(size * 0.26)
    cx = cy = size // 2
    for y in range(size):
        for x in range(size):
            if rounded(x, y, size, m, rad):
                dx, dy = x - cx, y - cy
                d = (dx * dx + dy * dy) ** 0.5
                if abs(d - size * 0.24) < max(1, size * 0.045):
                    buf[y][x] = WHITE
                elif d < size * 0.10:
                    buf[y][x] = WHITE
                else:
                    buf[y][x] = NAVY
    write_bmp(path, size, size, buf)


def main():
    os.makedirs(OUT, exist_ok=True)
    for s in (20, 32, 40):
        make_strip(s, os.path.join(OUT, "strip_%d.bmp" % s))
        make_main(s, os.path.join(OUT, "main_%d.bmp" % s))
    for f in sorted(os.listdir(OUT)):
        print(f, os.path.getsize(os.path.join(OUT, f)), "bytes")


if __name__ == "__main__":
    main()
