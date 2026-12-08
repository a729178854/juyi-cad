# -*- coding: utf-8 -*-
"""把 build/pkg 目录重新打包为可分发的 zip 安装包（可重复执行）。

用法: python tools/make_package.py [版本号]
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "build", "pkg")

REQUIRED = [
    "JuyiSheetMetal.Addin.dll",
    "巨逸钣金插件安装程序.exe",
    "使用说明.txt",
]

ICON_COUNT = 6


def main():
    ver = sys.argv[1] if len(sys.argv) > 1 else "v0.1"
    zip_path = os.path.join(ROOT, "build", "巨逸钣金插件-安装包-%s.zip" % ver)

    missing = [n for n in REQUIRED if not os.path.exists(os.path.join(PKG, n))]
    if missing:
        print("打包中止，缺少: %s" % missing)
        return 1
    icons = os.path.join(PKG, "icons")
    if not os.path.isdir(icons) or len(os.listdir(icons)) != ICON_COUNT:
        print("打包中止，icons 目录应有 %d 个文件" % ICON_COUNT)
        return 1

    entries = []
    for root, _dirs, files in os.walk(PKG):
        for f in sorted(files):
            full = os.path.join(root, f)
            entries.append((full, os.path.relpath(full, PKG).replace("\\", "/")))

    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for full, arc in entries:
            z.write(full, arc)

    print("已生成: %s" % zip_path)
    print("字节数: %d" % os.path.getsize(zip_path))
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            print("   %s" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
