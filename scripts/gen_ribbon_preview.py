# -*- coding: utf-8 -*-
"""
巨逸钣金插件 · 命令管理器功能栏 布局生成器

解决的问题（用户原话：「每一个功能栏 … 大小固定好」）：

  现版本用的是 swCommandTabButton_TextHorizontal(=4)，图标在左、文字在右，
  **按钮宽度由文字长度决定** —— 「一键解压缩」5 个字、「关于」2 个字，
  宽度天然参差不齐，这是功能栏固定不住的根因。

  改为 swCommandTabButton_TextBelow(=2)，图标在上、文字在下后，
  按钮宽度只取决于最长的一行文字。因此真正的「固定」手段是两条:
    1. 所有按钮文字统一为 <= 4 个中文字符（单行不折行，高度一致）
    2. 每个功能栏放相同数量的按钮（本案统一 2 个）

  枚举真值取自 src/libs/swconst 官方 Interop 元数据（不是靠记忆）：
    swCommandTabButton_NoText        = 1
    swCommandTabButton_TextBelow     = 2   <- 本方案采用
    swCommandTabButton_TextHorizontal= 4   <- 现版本，宽度不可控

用法: python scripts/gen_ribbon_preview.py
"""
import base64
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import gen_feature_icons as gi   # 复用同一套矢量源与光栅器，杜绝预览/实装两套皮

ICON_BMP = os.path.join(ROOT, "assets", "icons", "bmp")
OUT_DIR = os.path.join(ROOT, "assets", "ribbon")
OUT = os.path.join(OUT_DIR, "preview.html")

# ---------------------------------------------------------------- 尺寸规格
# 100% DPI（SW 自身会按系统缩放放大，这里定的是逻辑像素基准）
SPEC = {
    "ribbon_h": 104,    # 命令管理器主体高
    "icon": 32,         # 大按钮图标
    "btn_w": 72,        # 按钮宽（TextBelow）
    "btn_h": 64,        # 按钮高
    "box_pad": 6,       # 功能栏左右内边距
    "sep_w": 1,         # 功能栏分隔线宽
    "label": 13,        # 按钮文字字号
}
BTN_PER_BOX = 2
BOX_W = SPEC["btn_w"] * BTN_PER_BOX + SPEC["box_pad"] * 2

# ---------------------------------------------------------------- 功能栏规划
# 图标键名对应 scripts/gen_feature_icons.py 的产物，顺序即 AddCommandItem2 顺序
GROUPS = [
    ("展开", [("一键展开", "unwrap"), ("批量展开", "batch_unwrap")]),
    ("拆分", [("实体拆分", "split_body"), ("零件固定", "fix_comp")]),
    ("输出", [("导出 DXF", "export_dxf"), ("自动标注", "auto_dim")]),
    ("帮助", [("连接测试", "test_conn"), ("关于插件", "about")]),
]

NATIVE_TABS = ["特征", "草图", "曲面", "钣金", "焊件"]


def uri(key, px):
    with open(os.path.join(ICON_BMP, "%s_%d.bmp" % (key, px)), "rb") as f:
        return "data:image/bmp;base64," + base64.b64encode(f.read()).decode("ascii")


def build():
    boxes = []
    for title, btns in GROUPS:
        inner = "".join(
            '<div class="btn below"><img src="%s" width="32" height="32">'
            '<span class="lbl">%s</span></div>' % (uri(k, 32), t)
            for t, k in btns)
        boxes.append('<div class="box"><div class="boxbtns">%s</div>'
                     '<div class="boxtitle">%s</div></div>' % (inner, title))

    # 对照 1：现版本 TextHorizontal —— 宽度随文字长度浮动
    horiz = "".join(
        '<div class="btn horiz"><img src="%s" width="20" height="20">'
        '<span class="lbl">%s</span></div>' % (uri(k, 20), t)
        for t, k in [("一键解压缩", "unwrap"), ("关于", "about")])

    # 对照 2：统一 4 字后的 TextHorizontal
    horiz_fixed = "".join(
        '<div class="btn horiz"><img src="%s" width="20" height="20">'
        '<span class="lbl">%s</span></div>' % (uri(k, 20), t)
        for t, k in [("一键展开", "unwrap"), ("批量展开", "batch_unwrap"),
                     ("实体拆分", "split_body"), ("零件固定", "fix_comp")])

    # 对照 3：本方案 TextBelow
    below_demo = "".join(
        '<div class="btn below" style="width:%dpx;height:%dpx">'
        '<img src="%s" width="32" height="32"><span class="lbl">%s</span></div>'
        % (SPEC["btn_w"], SPEC["btn_h"], uri(k, 32), t)
        for t, k in [("一键展开", "unwrap"), ("批量展开", "batch_unwrap")])

    native = "".join('<span class="tab">%s</span>' % t for t in NATIVE_TABS)

    n = [0]
    order_rows = []

    def _row(t, k, title):
        n[0] += 1
        order_rows.append(
            '<tr><td>%d</td><td><img src="%s" width="24" height="24"></td>'
            "<td><b>%s</b></td><td>%s</td><td><code>%s</code></td></tr>"
            % (n[0], uri(k, 32), t, title, k))

    for title, btns in GROUPS:
        for t, k in btns:
            _row(t, k, title)

    total_w = BOX_W * len(GROUPS) + SPEC["sep_w"] * (len(GROUPS) - 1)

    html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>巨逸钣金插件 · 命令管理器功能栏布局</title>
<style>
  :root{
    --bg:#1B1D22; --panel:#22252B; --line:#3A3F48;
    --text:#EDEFF3; --muted:#98A2B0;
    --gold:#CFAE6E; --amber:#D69D29; --cyan:#6EBECF;
    --rbg:#F0F1F3; --rtab:#DFE2E6; --rtext:#1E242D; --rsep:#C4C8CE; --rhover:#DCE7F5;
  }
  body.theme-dark{--rbg:#2B2D31;--rtab:#212327;--rtext:#E6E9EE;--rsep:#4A4F58;--rhover:#3B4250}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font-family:"Microsoft YaHei UI","Segoe UI",system-ui,sans-serif;line-height:1.6}
  .wrap{max-width:1220px;margin:0 auto;padding:30px 26px 70px}
  header{border-bottom:1px solid var(--line);padding-bottom:20px;margin-bottom:24px;
         display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap}
  h1{font-size:23px;margin:0 0 6px}
  .sub{color:var(--muted);font-size:13px;max-width:780px}
  .btn{background:var(--panel);color:var(--text);border:1px solid var(--line);
       border-radius:8px;padding:8px 13px;font-size:12.5px;cursor:pointer}
  .btn:hover{border-color:var(--gold)}
  h2{font-size:15px;margin:30px 0 12px;padding-left:10px;border-left:3px solid var(--gold)}
  /* ---------- 模拟 SolidWorks 命令管理器 ---------- */
  .sw{border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--rbg)}
  .swtitle{background:var(--rtab);color:var(--rtext);font-size:11.5px;padding:5px 12px;
           border-bottom:1px solid var(--rsep)}
  .swtabs{display:flex;align-items:flex-end;gap:2px;background:var(--rbg);
          padding:0 8px;border-bottom:1px solid var(--rsep)}
  .swtabs .tab{font-size:12.5px;color:var(--rtext);padding:3px 14px;opacity:.72}
  .swtabs .tab.active{opacity:1;background:#FFF;font-weight:600;
                      border-top:2px solid var(--amber);border-radius:3px 3px 0 0}
  body.theme-dark .swtabs .tab.active{background:#33373F}
  .ribbon{display:flex;align-items:stretch;background:var(--rbg);
          height:__RIBBONH__px;padding:4px 0;position:relative}
  .box{display:flex;flex-direction:column;justify-content:space-between;
       padding:0 __BOXPAD__px;position:relative}
  .boxbtns{display:flex;padding-top:2px}
  .boxtitle{text-align:center;font-size:11.5px;color:var(--rtext);opacity:.78;
            padding-bottom:5px;letter-spacing:.5px}
  .sep{width:__SEPW__px;background:var(--rsep);margin:10px 0}
  .btn{display:flex;align-items:center;justify-content:center;cursor:pointer;
       color:var(--rtext);border:1px solid transparent;border-radius:3px}
  .btn:hover{background:var(--rhover);border-color:var(--rsep)}
  .btn.below{flex-direction:column;gap:3px;width:__BTNW__px;height:__BTNH__px;padding:0 3px}
  .btn.horiz{flex-direction:row;gap:7px;padding:4px 9px;height:28px;white-space:nowrap}
  .btn img{image-rendering:pixelated;flex:none}
  .btn .lbl{font-size:__LABEL__px;text-align:center;line-height:1.25}
  /* ---------- 尺寸标注 ---------- */
  .dims .box{outline:1px dashed var(--gold);outline-offset:-1px}
  .dims .btn.below{outline:1px dashed var(--cyan)}
  .dims-only{display:none}
  .dims .dims-only{display:block}
  .tag{position:absolute;font-size:10px;font-family:Consolas,monospace;color:var(--gold);
       background:var(--bg);padding:0 4px;border-radius:3px;white-space:nowrap;z-index:3}
  /* ---------- 其余 ---------- */
  .note{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--amber);
        border-radius:8px;padding:13px 16px;font-size:12.5px;color:var(--muted);margin-top:10px}
  .note b{color:var(--text)}
  table{border-collapse:collapse;width:100%;font-size:12.5px;margin-top:6px}
  th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line)}
  th{color:var(--muted);font-weight:500;font-size:11px}
  td img{image-rendering:pixelated;vertical-align:middle}
  code{font-family:Consolas,monospace;color:var(--amber);font-size:11.5px}
  .demo{border:1px solid var(--line);border-radius:8px;padding:16px;background:var(--panel)}
  .demorow{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0}
  .demorow .cap{font-size:11.5px;color:var(--muted);width:132px;flex:none}
  ul{margin:8px 0 0 18px;padding:0}li{margin:4px 0}
</style></head>
<body class="theme-light">
<div class="wrap">
  <header>
    <div style="flex:1;min-width:360px">
      <h1>巨逸钣金插件 · 命令管理器功能栏布局</h1>
      <div class="sub">4 个功能栏、每栏 2 个按钮，规格完全一致。图标取自
      <code>assets/icons/</code> 的真实 BMP 光栅结果（不是矢量放大）。
      点右上角开关可切换 SolidWorks 浅色 / 深色主题，检验图标在两套主题下是否都看得清。</div>
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap">
      <button class="btn" onclick="document.body.classList.toggle('theme-dark')">
        浅色 / 深色主题</button>
      <button class="btn" onclick="document.querySelector('.sw').classList.toggle('dims')">
        显示尺寸标注</button>
    </div>
  </header>

  <h2>一、功能栏实际效果</h2>
  <div class="sw">
    <div class="swtitle">SolidWorks 2024 · 命令管理器（模拟）</div>
    <div class="swtabs">__NATIVE__<span class="tab active">巨逸钣金</span></div>
    <div class="ribbon">
      __BOXES__
      <div class="tag dims-only" style="left:8px;top:-1px">
        功能栏 __BOXW__px = 按钮 __BTNW__&#215;2 + 内边距 __BOXPAD__&#215;2　｜　总宽 __TOTALW__px</div>
      <div class="tag dims-only" style="right:8px;bottom:-1px">
        按钮 __BTNW__&#215;__BTNH__　｜　图标 __ICON__&#215;__ICON__　｜　文字 __LABEL__px</div>
    </div>
  </div>
  <div class="note">
    <b>为什么要统一按钮文字长度：</b>
    TextBelow 模式下 SolidWorks 按「最长的一行文字」计算按钮宽度。
    文字一长一短，宽度就有宽有窄。所以把按钮名全部压到 4 个中文字符以内
    （「多实体拆分」改成「实体拆分」、「一键固定零件」改成「零件固定」），
    宽度才锁得住。<b>「导出 DXF」保留英文，因为 DXF 是行业通称，写成「导出图纸」反而不好认。</b>
  </div>

  <h2>二、为什么现版本固定不住（三种写法对照）</h2>
  <div class="demo">
    <div class="demorow"><span class="cap">现版本写法</span>__HORIZ__
      <span style="font-size:11.5px;color:var(--muted)">宽度随字数变化，参差不齐</span></div>
    <div class="demorow"><span class="cap">横向 + 统一 4 字</span>__HORIZFIX__
      <span style="font-size:11.5px;color:var(--muted)">宽度仍被最长那条拉齐，占地 column 很长</span></div>
    <div class="demorow"><span class="cap">本方案 TextBelow</span>__BELOW__
      <span style="font-size:11.5px;color:var(--muted)">图标在上、文字在下，宽度锁死</span></div>
  </div>
  <div class="note">
    对照结论：横向模式即使统一字数，按钮仍是「图标+文字」排成一行，4 个按钮会拉出很长一条。
    <b>TextBelow 是让每个功能栏尺寸一致的正确写法</b> —— 代价是每栏占地更高更宽，
    换来的是 4 个功能栏一模一样。8 个按钮分 4 栏，总宽 __TOTALW__px，1920 宽屏下放得下。
  </div>

  <h2>三、固定尺寸规格表</h2>
  <table>
    <tr><th>项目</th><th>取值</th><th>说明</th></tr>
    <tr><td>按钮文字样式</td><td><code>swCommandTabButton_TextBelow = 2</code></td>
        <td>现版本为 <code>TextHorizontal = 4</code>，宽度不可控，须改</td></tr>
    <tr><td>图标</td><td>32&#215;32</td><td>取自 <code>{键名}_32.bmp</code></td></tr>
    <tr><td>按钮</td><td>__BTNW__&#215;__BTNH__</td><td>4 字文案单行不折行，高度恒定</td></tr>
    <tr><td>每栏按钮数</td><td>__NBTN__ 个</td><td>4 个功能栏全部相同，宽度才一致</td></tr>
    <tr><td>功能栏宽</td><td>__BOXW__ px</td><td>__BTNW__&#215;__NBTN__ + __BOXPAD__&#215;2</td></tr>
    <tr><td>分隔线</td><td>__SEPW__ px</td><td>每栏之间一条竖线</td></tr>
    <tr><td>总宽</td><td>__TOTALW__ px</td>
        <td>1920 宽屏下 SW 命令管理器可用宽度通常 &gt; 700px，放得下；
            窗口偏窄时 SW 会折叠，因此<b>不建议再增加第 5 个功能栏</b></td></tr>
    <tr><td>字号</td><td>__LABEL__ px</td><td>与 SW 原生按钮一致</td></tr>
  </table>

  <h2>四、按钮顺序（必须与代码逐一对应）</h2>
  <table>
    <tr><th>序号</th><th>图标</th><th>按钮文字</th><th>所属功能栏</th><th>图标键名</th></tr>
    __ORDER__
  </table>
  <div class="note">
    SolidWorks 按<b>从左到右</b>分配按钮，序号必须与 <code>AddCommandItem2</code> 的调用顺序一致，
    且第 5 个入参（位图索引）要与 <code>IconList</code> 条带图顺序对应。
    <b>错一位会全部串位，且不报任何错</b>，只能靠肉眼察觉。
  </div>

  <h2>五、改代码时要动的地方</h2>
  <div class="note">
    <ul>
      <li>把 8 个 BMP 拷进 <code>build/pkg/icons/</code>，<code>IconList</code> 用<b>本节 Script 已生成的
          <code>ribbon_strip_20/32/40.bmp</code></b>（宽 = 8&#215;尺寸，已按第四节的分组顺序排好）。
          <b>不要</b>用 <code>strip_*.bmp</code> —— 那份是按图标<i>生成</i>顺序排的，与本方案的分组顺序不同，
          装上去会整体串位。</li>
      <li><code>AddCommandItem2</code> 由 3 个增到 8 个，顺序按第四节的表格。</li>
      <li>文本样式数组由 4 个 <code>TextHorizontal</code> 改为 8 个 <code>TextBelow</code>
          （真值 <b>2</b>，已从官方 swconst 元数据核对，非推测值）。</li>
      <li><code>AddCommandTabBox()</code> 调用 4 次，每次挂 2 个按钮，保证每栏规格一致。</li>
      <li>当前 v0.1 只有 3 个占位按钮，这套规划尚未写进 <code>JuyiAddin.cs</code>。</li>
    </ul>
  </div>
</div>
</body></html>"""

    rep = {
        "__RIBBONH__": str(SPEC["ribbon_h"]),
        "__BOXPAD__": str(SPEC["box_pad"]),
        "__SEPW__": str(SPEC["sep_w"]),
        "__BTNW__": str(SPEC["btn_w"]),
        "__BTNH__": str(SPEC["btn_h"]),
        "__LABEL__": str(SPEC["label"]),
        "__ICON__": str(SPEC["icon"]),
        "__BOXW__": str(BOX_W),
        "__TOTALW__": str(total_w),
        "__NBTN__": str(BTN_PER_BOX),
        "__NATIVE__": native,
        "__BOXES__": '<div class="sep"></div>'.join(boxes),
        "__HORIZ__": horiz,
        "__HORIZFIX__": horiz_fixed,
        "__BELOW__": below_demo,
        "__ORDER__": "".join(order_rows),
    }
    for k, v in rep.items():
        html = html.replace(k, v)

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)

    print("功能栏布局预览: %s" % OUT)
    print("  功能栏 %d 个，每栏 %d 按钮，栏宽 %dpx，总宽 %dpx"
          % (len(GROUPS), BTN_PER_BOX, BOX_W, total_w))
    for t, btns in GROUPS:
        print("    [%-4s] %s" % (t, " / ".join(b[0] for b in btns)))


# ---------------------------------------------------------------- 条带图
# 关键：现有 assets/icons/bmp/strip_*.bmp 是按「图标生成顺序」排的
#      （auto_dim, fix_comp, unwrap, ...），而功能栏是「分组顺序」
#      （unwrap, batch_unwrap, ...）。两者不一致会导致 SW 里图标全部串位，
#      且不报任何错。所以这里按功能栏的最终分组顺序重新出一版条带图。
def build_strips():
    by_key = {ic[0]: ic[3] for ic in gi.ICONS}
    order = [(t, b[0], b[1]) for t, btns in GROUPS for b in btns]
    layers_list = [by_key[k] for _, _, k in order]
    missing = [k for _, _, k in order if k not in by_key]
    assert not missing, "功能栏引用了不存在的图标: %s" % missing

    out = []
    for s in (20, 32, 40):
        p = os.path.join(ICON_BMP, "ribbon_strip_%d.bmp" % s)
        n = gi.make_strip(s, p, layers_list)
        out.append((s, n))
    return order, out


if __name__ == "__main__":
    build()
    order, strips = build_strips()
    print("  条带图（按功能栏分组顺序，宽 = 8 x 尺寸）:")
    for s, n in strips:
        print("    ribbon_strip_%d.bmp  %d 字节" % (s, n))
    print("  分配顺序:")
    for i, (t, cn, key) in enumerate(order):
        print("    [%d] %s / %-10s -> %s" % (i, t, cn, key))
