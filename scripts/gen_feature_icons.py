# -*- coding: utf-8 -*-
"""
巨逸钣金插件 · 功能图标生成器

设计依据（ui-ux-pro-max 引擎 + SolidWorks 实测约束）：
  产品类型  Developer Tool → 风格 Industrial / Utility（industrial、utility、grid lines）
  配色      Corporate Complementary 017 金 #CFAE6E / 琥珀 #D69D29 + 钣金冷灰
  无障碍    UX-003「不单靠颜色传意」→ 8 个图标靠**形状**区分，颜色只作品牌分组
            UX-002「UI 组件对比度 >= 3:1」→ 深炭描边保证浅色主题可见，
                                            金色填充保证深色主题可见

单一矢量源：同一套 0..100 归一化图形描述，同时产出
  1. BMP（8bpp 256 色，品红=透明）—— SolidWorks 实际加载的格式
  2. SVG —— 预览页放大不失真，且与 BMP 来自同一份定义，不存在"预览好看、实装走样"

光栅化要点：
  · 4x4 超采样；只要任一子样本命中图形该像素就不透明（细线不被吃掉），
    颜色取非透明子样本的多数票。
  · SolidWorks 只做二值抠图（品红=透明），没有 alpha，
    所以不存在"半透明边缘"，轮廓必须用几何而非渐变来平滑。

用法: python scripts/gen_feature_icons.py
"""
import base64
import math
import os
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BMP_DIR = os.path.join(ROOT, "assets", "icons", "bmp")
SVG_DIR = os.path.join(ROOT, "assets", "icons", "svg")
PREVIEW = os.path.join(ROOT, "assets", "icons", "preview.html")

SIZES = (20, 32, 40)
SS = 4  # 超采样倍数

# ---------------------------------------------------------------- 调色板
# 索引固定：0 必须是品红（SolidWorks 以位图四角像素为透明色）
PALETTE = [
    (255, 0, 255),    # 0 TRANS  品红 = 透明
    (30, 36, 45),     # 1 EDGE   炭 #1E242D  描边/主体（浅色主题靠它）
    (110, 127, 144),  # 2 METAL  钣金冷灰 #6E7F90 结构主体
    (185, 196, 208),  # 3 HI     浅冷灰（非纯白，避免浅底丢失）
    (214, 157, 41),   # 4 AMBER  琥珀 #D69D29 强调（深色主题靠它）
    (207, 174, 110),  # 5 GOLD   金 #CFAE6E  强调亮部
    (69, 186, 142),   # 6 GREEN  成功绿 #45BA8E
    (228, 88, 117),   # 7 RED    失败红 #E45875
    (90, 102, 120),   # 8 SHADOW 暗灰 #5A6678 次结构/阴影
]
TRANS, EDGE, METAL, HI, AMBER, GOLD, GREEN, RED, SHADOW = range(9)


def hexof(idx):
    r, g, b = PALETTE[idx]
    return "#%02X%02X%02X" % (r, g, b)


# ---------------------------------------------------------------- 图元判定
def _in_rect(p, x, y, w, h, r):
    u, v = p
    ix, iy = u - x, v - y
    if ix < 0 or iy < 0 or ix >= w or iy >= h:
        return False
    r = min(r, w / 2.0, h / 2.0)
    dx = min(ix, w - ix)
    dy = min(iy, h - iy)
    if dx >= r or dy >= r:
        return True
    return (r - dx) ** 2 + (r - dy) ** 2 <= r * r


def _in_poly(p, pts):
    u, v = p
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > v) != (y2 > v):
            xin = x1 + (v - y1) * (x2 - x1) / float(y2 - y1)
            if u < xin:
                inside = not inside
    return inside


def _seg_dist(p, x1, y1, x2, y2):
    u, v = p
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(u - x1, v - y1)
    t = ((u - x1) * dx + (v - y1) * dy) / float(dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(u - (x1 + t * dx), v - (y1 + t * dy))


def _in_line(p, x1, y1, x2, y2, w):
    if _seg_dist(p, x1, y1, x2, y2) <= w / 2.0:
        return True
    # 圆端帽：与 SVG 的 stroke-linecap="round" 保持一致
    return math.hypot(p[0] - x1, p[1] - y1) <= w / 2.0 or \
        math.hypot(p[0] - x2, p[1] - y2) <= w / 2.0


def _in_circle(p, cx, cy, r):
    return math.hypot(p[0] - cx, p[1] - cy) <= r


def _in_ring(p, cx, cy, r, w):
    return abs(math.hypot(p[0] - cx, p[1] - cy) - r) <= w / 2.0


def star_points(cx, cy, ro, ri, n=4, rot=0.0):
    pts = []
    for i in range(n * 2):
        rad = ro if i % 2 == 0 else ri
        a = math.radians(rot + i * 180.0 / n)
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    return pts


def point_in(shape, p):
    k = shape[0]
    if k == "rect":
        return _in_rect(p, *shape[1:])
    if k == "poly":
        return _in_poly(p, shape[1])
    if k == "line":
        return _in_line(p, *shape[1:])
    if k == "circle":
        return _in_circle(p, *shape[1:])
    if k == "ring":
        return _in_ring(p, *shape[1:])
    if k == "star":
        cx, cy, ro, ri, n, rot = shape[1:]
        return _in_poly(p, star_points(cx, cy, ro, ri, n, rot))
    raise ValueError("未知图元: %s" % k)


# ---------------------------------------------------------------- 图标定义
# 坐标空间 0..100，安全区约 6..94（不贴边，避免 SolidWorks 按钮裁切）
ICONS = [
    ("auto_dim", "自动标注", "尺寸线 + 双向箭头；右上四角星表示「自动」", [
        (METAL, [("line", 14, 26, 56, 26, 11)]),
        (EDGE, [("line", 14, 70, 86, 70, 6),
                ("poly", [(10, 70), (28, 61), (28, 79)]),
                ("poly", [(90, 70), (72, 61), (72, 79)])]),
        (AMBER, [("star", 80, 20, 16, 7, 4, 0)]),
    ]),
    ("fix_comp", "一键固定零件", "图钉钉入钣金薄板；钉头为琥珀，针为炭描边", [
        (METAL, [("poly", [(26, 62), (78, 54), (78, 74), (26, 82)])]),
        (EDGE, [("line", 38, 32, 55, 66, 8)]),
        (EDGE, [("circle", 34, 26, 15)]),
        (AMBER, [("circle", 34, 26, 11)]),
    ]),
    ("unwrap", "一键展开", "上方 L 形折弯件 → 下方平直板，中间向下箭头表示动作", [
        (METAL, [("line", 30, 13, 30, 40, 10),
                 ("line", 30, 34, 62, 34, 10)]),
        (EDGE, [("line", 50, 50, 50, 60, 7),
                ("poly", [(36, 60), (64, 60), (50, 74)])]),
        (AMBER, [("line", 20, 88, 80, 88, 11)]),
    ]),
    ("batch_unwrap", "批量展开", "三条长度不等的展开件（左对齐，长度递增再收）+ 琥珀箭头", [
        (METAL, [("line", 14, 26, 46, 26, 10),
                 ("line", 14, 50, 66, 50, 10),
                 ("line", 14, 74, 54, 74, 10)]),
        (AMBER, [("poly", [(78, 34), (94, 50), (78, 66)])]),
    ]),
    ("split_body", "多实体拆分", "左侧一整块 → 右侧拆出的两块，大小差异表达「1 拆成多」", [
        (METAL, [("rect", 6, 26, 36, 48, 4)]),
        (AMBER, [("rect", 52, 18, 40, 20, 3),
                 ("rect", 52, 62, 40, 20, 3)]),
    ]),
    ("export_dxf", "导出 DXF", "折角文档 + 右下导出箭头（20px 下文字不可读，故不写字）", [
        (METAL, [("poly", [(20, 12), (52, 12), (72, 32), (72, 80), (20, 80)])]),
        (EDGE, [("line", 30, 38, 58, 38, 5),
                ("line", 30, 50, 58, 50, 5),
                ("line", 30, 62, 50, 62, 5)]),
        (AMBER, [("line", 66, 58, 86, 78, 7),
                 ("poly", [(82, 68), (94, 80), (74, 80)])]),
    ]),
    ("test_conn", "连接测试", "信号环 + 成功绿对勾（颜色在此处承载状态语义，故辅以勾形）", [
        (METAL, [("ring", 50, 50, 27, 9)]),
        (GREEN, [("line", 35, 51, 45, 62, 8),
                 ("line", 45, 62, 67, 37, 8)]),
    ]),
    ("about", "关于", "信息环 + i 字形", [
        (METAL, [("ring", 50, 50, 28, 9)]),
        (EDGE, [("circle", 50, 28, 6),
                ("line", 50, 43, 50, 68, 8)]),
    ]),
]

# 选项卡主图标（品牌）：钣金折弯路径 + 琥珀
MAIN_ICON = [
    (EDGE, [("rect", 8, 8, 84, 84, 18)]),
    (SHADOW, [("rect", 12, 12, 76, 76, 15)]),
    (AMBER, [("line", 30, 74, 30, 36, 13),
             ("line", 30, 66, 68, 66, 13)]),
    (GOLD, [("line", 30, 40, 62, 40, 9)]),
]


# ---------------------------------------------------------------- 光栅化
def raster(layers, size):
    """返回 buf[y][x] = 调色板索引。layers 自底向顶。"""
    buf = [[TRANS] * size for _ in range(size)]
    span = 100.0 / size
    for py in range(size):
        for px in range(size):
            votes = {}
            for sy in range(SS):
                v = (py + (sy + 0.5) / SS) * span
                for sx in range(SS):
                    u = (px + (sx + 0.5) / SS) * span
                    hit = TRANS
                    for color, shapes in layers:
                        for s in shapes:
                            if point_in(s, (u, v)):
                                hit = color
                                break
                    votes[hit] = votes.get(hit, 0) + 1
            solid = [(c, n) for c, n in votes.items() if c != TRANS]
            if solid:
                buf[py][px] = max(solid, key=lambda kv: kv[1])[0]
    return buf


def write_bmp(path, w, h, buf):
    """8 位调色板 BMP，自底向上。

    位深 8 时调色板必须是完整 256 项（1024 字节）。只写实际用到的前几项
    会让 bfOffBits 与真实数据位置错位 —— 文件头看似合法、像素全部错位，
    这类缺陷只能靠「文件长度 >= 偏移 + 行宽 x 高」检出。
    """
    stride = (w + 3) // 4 * 4
    data_size = stride * h
    offset = 14 + 40 + 256 * 4
    size = offset + data_size

    used = max(max(row) for row in buf)
    if used >= len(PALETTE):
        raise ValueError("像素索引 %d 超出已定义调色板 %d 项" % (used, len(PALETTE)))

    full = list(PALETTE) + [(0, 0, 0)] * (256 - len(PALETTE))
    assert len(full) == 256

    hdr = struct.pack("<2sIHHI", b"BM", size, 0, 0, offset)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 8, 0, data_size, 0, 0, 256, 0)
    pal = b"".join(struct.pack("<BBBB", b, g, r, 0) for (r, g, b) in full)
    assert len(pal) == 1024
    rows = bytearray()
    for y in range(h - 1, -1, -1):
        row = bytearray(buf[y])
        row.extend(b"\x00" * (stride - w))
        rows.extend(row)
    assert len(rows) == data_size
    with open(path, "wb") as f:
        f.write(hdr + info + pal + bytes(rows))
    return size


def make_strip(size, path, layers_list):
    """条带：n 个按钮横向排布（SolidWorks IconList 的形制）"""
    n = len(layers_list)
    w = size * n
    buf = [[TRANS] * w for _ in range(size)]
    for i, layers in enumerate(layers_list):
        cell = raster(layers, size)
        for y in range(size):
            for x in range(size):
                if cell[y][x] != TRANS:
                    buf[y][i * size + x] = cell[y][x]
    return write_bmp(path, w, size, buf)


# ---------------------------------------------------------------- SVG 输出
def svg_of(layers, size=128):
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
             'width="%d" height="%d">' % (size, size)]
    for color, shapes in layers:
        fill = hexof(color)
        for s in shapes:
            k = s[0]
            if k == "rect":
                _x, _y, _w, _h, _r = s[1:]
                parts.append('<rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="%s"/>'
                             % (_x, _y, _w, _h, _r, fill))
            elif k == "poly":
                pts = " ".join("%g,%g" % p for p in s[1])
                parts.append('<polygon points="%s" fill="%s"/>' % (pts, fill))
            elif k == "line":
                x1, y1, x2, y2, w = s[1:]
                parts.append('<path d="M%g %g L%g %g" stroke="%s" stroke-width="%g" '
                             'stroke-linecap="round" fill="none"/>' % (x1, y1, x2, y2, fill, w))
            elif k == "circle":
                cx, cy, r = s[1:]
                parts.append('<circle cx="%g" cy="%g" r="%g" fill="%s"/>' % (cx, cy, r, fill))
            elif k == "ring":
                cx, cy, r, w = s[1:]
                parts.append('<circle cx="%g" cy="%g" r="%g" fill="none" stroke="%s" '
                             'stroke-width="%g"/>' % (cx, cy, r, fill, w))
            elif k == "star":
                pts = " ".join("%g,%g" % p for p in star_points(*s[1:]))
                parts.append('<polygon points="%s" fill="%s"/>' % (pts, fill))
    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------- 校验
def coverage(buf, size):
    n = sum(1 for row in buf for c in row if c != TRANS)
    return n / float(size * size)


def check(buf, size, name):
    """20px 下的墨量决定小尺寸是否还看得清：
    < 18% 图形太稀疏会糊掉，> 68% 会糊成一团。"""
    cov = coverage(buf, size)
    corners = [buf[0][0], buf[0][size - 1], buf[size - 1][0], buf[size - 1][size - 1]]
    ok_cov = 0.18 <= cov <= 0.68
    ok_corner = all(c == TRANS for c in corners)
    return ok_cov and ok_corner, cov, ok_corner


# ---------------------------------------------------------------- 主流程
def main():
    os.makedirs(BMP_DIR, exist_ok=True)
    os.makedirs(SVG_DIR, exist_ok=True)

    report = []
    for key, cn, desc, layers in ICONS:
        with open(os.path.join(SVG_DIR, key + ".svg"), "w", encoding="utf-8") as f:
            f.write(svg_of(layers))
        for s in SIZES:
            buf = raster(layers, s)
            ok, cov, corner = check(buf, s, key)
            p = os.path.join(BMP_DIR, "%s_%d.bmp" % (key, s))
            write_bmp(p, s, s, buf)
            if s == 20:
                report.append((key, cn, ok, cov, corner))

    # 条带（8 个按钮）+ 选项卡主图标
    for s in SIZES:
        make_strip(s, os.path.join(BMP_DIR, "strip_%d.bmp" % s),
                   [ic[3] for ic in ICONS])
        write_bmp(os.path.join(BMP_DIR, "main_%d.bmp" % s), s, s, raster(MAIN_ICON, s))
    with open(os.path.join(SVG_DIR, "_main.svg"), "w", encoding="utf-8") as f:
        f.write(svg_of(MAIN_ICON))

    print("=" * 72)
    print("功能图标生成报告（20px 下的可辨识度 = 确定性校验）")
    print("=" * 72)
    for key, cn, ok, cov, corner in report:
        print("[%s] %-14s %-8s 墨量 %5.1f%%  四角透明 %s"
              % ("PASS" if ok else "FAIL", cn, key, cov * 100, "是" if corner else "否"))
    bad = [r for r in report if not r[2]]
    print("-" * 72)
    print("图标 %d 个，20px 可辨识度校验未通过 %d 个" % (len(report), len(bad)))

    build_preview()
    print("预览页: %s" % PREVIEW)


# ---------------------------------------------------------------- 预览页
def bmp_data_uri(path):
    with open(path, "rb") as f:
        return "data:image/bmp;base64," + base64.b64encode(f.read()).decode("ascii")


def build_preview():
    cards = []
    for key, cn, desc, layers in ICONS:
        with open(os.path.join(SVG_DIR, key + ".svg"), encoding="utf-8") as f:
            svg = f.read()
        cells = []
        for s in SIZES:
            cells.append(
                '<div class="raster"><img src="%s" style="width:%dpx;height:%dpx">'
                '<span>%d</span></div>'
                % (bmp_data_uri(os.path.join(BMP_DIR, "%s_%d.bmp" % (key, s))), s, s, s))
        cells.append(
            '<div class="raster big"><img src="%s" style="width:72px;height:72px">'
            '<span>20&#215;4</span></div>'
            % bmp_data_uri(os.path.join(BMP_DIR, "%s_20.bmp" % key)))
        cards.append("""
        <div class="card">
          <div class="glyph">%s</div>
          <div class="meta">
            <div class="cn">%s</div>
            <div class="key">%s</div>
            <div class="desc">%s</div>
          </div>
          <div class="rasters">%s</div>
        </div>""" % (svg, cn, key, desc, "".join(cells)))

    strip = []
    for s in SIZES:
        strip.append('<div class="striprow"><span class="tag">%dpx 条带</span>'
                     '<img src="%s" style="height:%dpx"></div>'
                     % (s, bmp_data_uri(os.path.join(BMP_DIR, "strip_%d.bmp" % s)), s))

    names = "".join('<div class="tip"><img src="%s" style="width:32px;height:32px">'
                    '<b>%s</b></div>'
                    % (bmp_data_uri(os.path.join(BMP_DIR, "%s_32.bmp" % k)), c)
                    for k, c, _d, _l in ICONS)

    order_rows = "".join(
        '<tr><td>%d</td><td><img src="%s" style="width:24px;height:24px"></td>'
        '<td><b>%s</b></td><td><code>%s</code></td>'
        '<td><code>AddCommandItem2 #%d</code></td></tr>'
        % (i + 1, bmp_data_uri(os.path.join(BMP_DIR, "%s_32.bmp" % k)), c, k, i)
        for i, (k, c, _d, _l) in enumerate(ICONS))

    swatches = "".join(
        '<div class="sw"><i style="background:%s"></i><code>%s</code><span>%s</span></div>'
        % (hexof(i), hexof(i), n)
        for i, n in [(1, "炭 描边"), (2, "钣金冷灰 主体"), (4, "琥珀 强调"),
                     (5, "金 强调亮"), (6, "成功绿"), (7, "失败红"), (8, "暗灰 次结构")])

    html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>巨逸钣金插件 · 功能图标整体案例</title>
<style>
  :root{
    --bg:#0E1116; --surface:#171C23; --surface2:#1E242D; --border:#2A323D;
    --text:#EDEFF3; --muted:#9AA6B4; --gold:#CFAE6E; --amber:#D69D29; --green:#45BA8E;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font-family:"Microsoft YaHei UI","Segoe UI",system-ui,sans-serif;line-height:1.6}
  body.light{--bg:#F2F4F7;--surface:#FFFFFF;--surface2:#E9EDF2;--border:#D3DAE3;
             --text:#14181D;--muted:#5A6675}
  .wrap{max-width:1180px;margin:0 auto;padding:34px 26px 70px}
  header{display:flex;align-items:flex-start;gap:18px;flex-wrap:wrap;
         border-bottom:1px solid var(--border);padding-bottom:22px;margin-bottom:26px}
  h1{font-size:24px;margin:0 0 6px}
  .sub{color:var(--muted);font-size:13px;max-width:760px}
  .btn{background:var(--surface2);color:var(--text);border:1px solid var(--border);
       border-radius:8px;padding:8px 14px;font-size:12.5px;cursor:pointer}
  .btn:hover{border-color:var(--gold)}
  h2{font-size:15px;margin:34px 0 14px;padding-left:10px;border-left:3px solid var(--gold)}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px}
  .card{background:var(--surface);border:1px solid var(--border);border-radius:12px;
        padding:16px;display:grid;grid-template-columns:88px 1fr;gap:14px;align-items:start}
  .glyph{width:80px;height:80px;display:grid;place-items:center;
         background:var(--surface2);border-radius:10px}
  .glyph svg{width:64px;height:64px}
  .cn{font-size:14.5px;font-weight:600}
  .key{font-family:Consolas,monospace;font-size:11px;color:var(--amber);margin:2px 0 6px}
  .desc{font-size:12px;color:var(--muted)}
  .rasters{grid-column:1/-1;display:flex;align-items:flex-end;gap:12px;
           border-top:1px solid var(--border);padding-top:12px;margin-top:4px}
  .raster{display:flex;flex-direction:column;align-items:center;gap:4px}
  .raster span{font-size:10px;color:var(--muted);font-family:Consolas,monospace}
  .raster img{image-rendering:pixelated}
  .raster.big img{image-rendering:pixelated;filter:drop-shadow(0 1px 2px rgba(0,0,0,.4))}
  .striprow{display:flex;align-items:center;gap:14px;margin:10px 0}
  .tag{font-size:11px;color:var(--muted);width:80px;flex:none}
  .striprow img{image-rendering:pixelated}
  .toolbar{background:var(--surface);border:1px solid var(--border);border-radius:10px;
           padding:14px;display:flex;gap:6px;flex-wrap:wrap}
  .tip{display:flex;flex-direction:column;align-items:center;gap:5px;width:74px}
  .tip b{font-size:10.5px;font-weight:500;color:var(--muted);text-align:center}
  .tip img{image-rendering:pixelated}
  .pal{display:flex;gap:16px;flex-wrap:wrap}
  .sw{display:flex;align-items:center;gap:7px;font-size:11.5px}
  .sw i{width:18px;height:18px;border-radius:4px;display:block;
        box-shadow:inset 0 0 0 1px rgba(128,128,128,.45)}
  .sw code{font-family:Consolas,monospace;color:var(--muted)}
  .note{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--amber);
        border-radius:8px;padding:14px 16px;font-size:12.5px;color:var(--muted);margin-top:8px}
  .note b{color:var(--text)}
  ul{margin:8px 0 0 18px;padding:0}
  li{margin:4px 0}
  table{border-collapse:collapse;width:100%%;font-size:12.5px;margin-top:6px}
  th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--border)}
  th{color:var(--muted);font-weight:500;font-size:11px}
  td img{image-rendering:pixelated;vertical-align:middle}
  code{font-family:Consolas,monospace;color:var(--amber);font-size:11.5px}
</style></head><body>
<div class="wrap">
  <header>
    <div style="flex:1;min-width:340px">
      <h1>巨逸钣金插件 · 功能图标整体案例</h1>
      <div class="sub">8 个命令按钮图标，同一套矢量描述同时产出 SolidWorks 实际加载的
      8 位 BMP（品红=透明）与预览用的 SVG。下方「原尺寸」与「20&#215;4」两列是
      <b>真实光栅结果</b>，不是矢量放大 —— 小尺寸糊不糊，看这两列就知道。</div>
    </div>
    <button class="btn" onclick="document.body.classList.toggle('light')">
      切换浅色 / 深色底（模拟 SolidWorks 两套主题）</button>
  </header>

  <h2>一、图标总览</h2>
  <div class="grid">%s</div>

  <h2>二、SolidWorks 命令管理器实际形态（条带图 IconList）</h2>
  %s
  <div class="note">
    条带图 = 所有按钮横向排成一行，宽度 = 按钮数 &#215; 尺寸。SolidWorks 按顺序取用，
    因此 <b>图标顺序必须与代码里 AddCommandItem2 的调用顺序严格一致</b>，否则按钮会错位。
  </div>

  <h2>三、带 ToolTip 的模拟工具栏（32px）</h2>
  <div class="toolbar">%s</div>
  <div class="note">
    无障碍 P0（UX-001）：每个图标按钮都必须有可访问名称 / ToolTip。
    图标只负责<b>快速识别</b>，不负责<b>首次理解</b>。
  </div>

  <h2>四、调色板</h2>
  <div class="pal">%s</div>
  <div class="note">
    <b>为什么不用纯白：</b>SolidWorks 有浅色主题，纯白高光在浅底上会消失。
    这里用浅冷灰 #B9C4D0 代替。<br>
    <b>为什么要双保险：</b>深炭描边 #1E242D 保证浅色主题下可辨，
    琥珀填充 #D69D29 保证深色主题下可辨 —— 满足 UX-002「UI 组件对比度 ≥ 3:1」。<br>
    <b>为什么不靠颜色区分功能（UX-003）：</b>8 个图标的形状互不相同，
    把颜色全部去掉后仍能靠轮廓区分；颜色只做品牌分组与状态表达。
  </div>

  <h2>五、技术约束（生成器已按此实现）</h2>
  <div class="note">
    <ul>
      <li>8bpp 256 色调色板，<b>必须写满 256 项</b>；只写前几项会让像素数据整体错位（本项目曾踩过）。</li>
      <li>SolidWorks 以位图<b>四角像素</b>为透明色，四角必须是品红 (255,0,255)，
          且图形内部不能出现品红，否则会抠出破洞。</li>
      <li>位图<b>没有 alpha 通道</b>，不存在半透明边缘，轮廓只能靠几何平滑。</li>
      <li>尺寸取自官方允许列表 {20, 32, 40}，IconList 与 MainIconList 两列数组顺序必须一致。</li>
      <li>20px 下文字不可读，因此图标内<b>不出现任何文字</b>（含 "DXF"）。</li>
    </ul>
  </div>

  <h2>六、接进插件时最容易错的一步：图标顺序</h2>
  <table>
    <tr><th>序号</th><th>图标</th><th>功能</th><th>标识</th><th>对应代码</th></tr>
    %s
  </table>
  <div class="note">
    SolidWorks 按<b>从左到右</b>切分条带图并依次分配给命令按钮，
    所以上表的序号必须与 <code>AddCommandItem2</code> 的调用顺序<b>逐一对应</b>。
    顺序错一位，全部按钮的图标都会串位 —— 且不会报错，只能靠肉眼发现。<br><br>
    <b>当前状态：</b>v0.1 安装包里用的仍是占位的圆/方/菱图形（3 个按钮）。
    这一套 8 个功能图标还在 <code>assets/icons/</code>，等你确认观感后再替换进
    <code>build/pkg/icons/</code> 并同步代码里的按钮定义。
  </div>
</div>
</body></html>""" % ("".join(cards), "".join(strip), names, swatches, order_rows)

    with open(PREVIEW, "w", encoding="utf-8") as f:
        f.write(html)


if __name__ == "__main__":
    main()
