# -*- coding: utf-8 -*-
"""安装程序 WPF 界面 冒烟测试（真机运行，非静态检查）。

做三件事：
  1. 启动安装程序，确认窗口真的建起来（XAML/BAML、资源、数据模板全部解析成功）
  2. 枚举可访问控件树，确认每个交互控件都有可访问名称
  3. 点击「安装插件」，等流程跑完，确认进度步骤全部变 Ok、结果横幅出现

用法: python tools/ui_smoke.py [--exe 路径] [--no-click]

依赖: pip install uiautomation
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW_TITLE = "巨逸钣金插件 安装程序"

# 必须能读到的可访问名称（无障碍门禁）
REQUIRED_NAMES = ["安装插件", "卸载插件", "打开安装目录", "完成并关闭", "最小化", "关闭"]


def dump(control, depth, out, limit_depth=8):
    """uiautomation 默认走 UIA 原始视图，Collapsed 的元素也会列出来，
    所以必须标注 IsOffscreen，否则会把隐藏的控件误判成"显示出来了"。"""
    if depth > limit_depth:
        return
    for c in control.GetChildren():
        name = (c.Name or "").strip()
        if name:
            tag = ""
            try:
                if c.IsOffscreen:
                    tag = "  <隐藏>"
            except Exception:
                pass
            out.append("  " * depth + "[%s] %s%s" % (c.ControlTypeName, name, tag))
        dump(c, depth + 1, out, limit_depth)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=os.path.join(ROOT, "build", "pkg", "巨逸钣金插件安装程序.exe"))
    ap.add_argument("--no-click", action="store_true")
    args = ap.parse_args()

    import uiautomation as auto

    if not os.path.exists(args.exe):
        print("FAIL 找不到安装程序: %s" % args.exe)
        return 1

    print("启动: %s" % args.exe)
    proc = subprocess.Popen([args.exe], cwd=os.path.dirname(args.exe))
    fail = 0
    try:
        w = auto.WindowControl(searchDepth=1, Name=WINDOW_TITLE)
        if not w.Exists(maxSearchSeconds=20):
            print("FAIL 窗口未在 20 秒内出现（XAML 加载可能抛异常）")
            return 1
        print("OK   窗口已建立: %s" % WINDOW_TITLE)

        out = []
        dump(w, 0, out)
        print("OK   控件树枚举完成，可访问元素 %d 个" % len(out))
        for line in out:
            print(line)

        missing = []
        flat = "\n".join(out)
        for n in REQUIRED_NAMES:
            if n not in flat:
                missing.append(n)
        if missing:
            print("FAIL 缺少可访问名称: %s" % missing)
            fail = 1
        else:
            print("OK   6 个关键控件的可访问名称齐全")

        if args.no_click:
            print("--no-click 已跳过流程验证")
            return fail

        btn = w.ButtonControl(Name="安装插件")
        if not btn.Exists(maxSearchSeconds=5):
            print("FAIL 找不到「安装插件」按钮")
            return 1

        print("点击「安装插件」，等待流程结束…")
        btn.Click()
        deadline = time.time() + 90
        banner = None
        while time.time() < deadline:
            time.sleep(1.5)
            flat2 = []
            dump(w, 0, flat2)
            joined = "\n".join(flat2)
            for line in flat2:
                if "<隐藏>" in line:
                    continue
                for headline in ("安装完成", "安装未通过校验", "需要管理员权限", "安装包不完整", "文件部署失败", "COM 注册失败"):
                    if headline in line:
                        banner = headline
                        break
                if banner:
                    break
            if banner:
                break
        if not banner:
            print("FAIL 90 秒内未出现结果横幅")
            fail = 1
        else:
            print("OK   结果横幅: %s" % banner)
            if banner != "安装完成":
                print("FAIL 安装流程未在界面上成功收尾")
                fail = 1

        # 进度步骤的图标由 DataTrigger 切换，全部成功时每个步骤名旁应有 ✓
        ok_marks = 0
        flat3 = []
        dump(w, 0, flat3)
        for line in flat3:
            if "\u2713" in line and "<隐藏>" not in line:
                ok_marks += 1
        print("OK/INFO 界面上出现 ✓ 标记 %d 处（5 步全成功时应 >= 5）" % ok_marks)
        if banner == "安装完成" and ok_marks < 5:
            print("FAIL DataTrigger 未按状态切换图标")
            fail = 1
        return fail
    finally:
        try:
            # 走界面自身的关闭按钮，顺便验证关闭路径
            cb = auto.ButtonControl(searchDepth=3, Name="关闭")
            if cb.Exists(maxSearchSeconds=3):
                cb.Click()
                time.sleep(1)
        except Exception:
            pass
        if proc.poll() is None:
            proc.kill()
        print("已结束安装程序进程")


if __name__ == "__main__":
    sys.exit(main())
