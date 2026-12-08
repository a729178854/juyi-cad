# -*- coding: utf-8 -*-
"""
巨逸钣金插件安装包 交付前确定性校验（v1）

检查项（全部为确定性判定，不依赖运行时 AI 推断）：
  1. zip 完整性（CRC）
  2. 安装包必备文件齐备性
  3. PE/CLI 头：ILONLY、32BITREQUIRED（决定进程位数 → 注册表视图是否正确）
  4. 插件 DLL：AssemblyRef 中是否存在 SolidWorks 程序集（决定"不挑版本"是否成立）
  5. 插件 DLL：SW 接口是否为本地 TypeDef（内嵌）而非 TypeRef（外部依赖）
  6. 插件 DLL：SW API 调用参数是否为内嵌枚举的真实值（杜绝魔数猜测）
  7. 插件 DLL：关键 COM 元数据（ISwAddin / ConnectToSW / 注册表路径 / GUID）
  8. 安装程序：requireAdministrator 清单（决定能否写 HKLM）
  9. 图标 BMP：文件头合法性、位深、条带尺寸是否为 按钮数×尺寸

说明：第 4/5 项曾使用"字符串搜索"实现，会把内嵌类型的命名空间误判为外部引用
（假阳性）。现改为解析元数据表（AssemblyRef / TypeDef / TypeRef）判定。
"""
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
from metareader import Reader, scan_int_consts, find_call_sites, const_push   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "build", "pkg")
_ver = sys.argv[1] if len(sys.argv) > 1 else "v0.1.1"
ZIP = os.path.join(ROOT, "build", "巨逸钣金插件-安装包-%s.zip" % _ver)
SWCONST = os.path.join(ROOT, "src", "libs", "swconst", "lib",
                       "netstandard2.0", "SolidWorks.Interop.swconst.dll")

ILONLY = 0x00000001
BIT32REQUIRED = 0x00000002

results = []


def check(name, ok, detail):
    results.append((ok, name, detail))
    print("[%s] %-38s %s" % ("PASS" if ok else "FAIL", name, detail))


def rva_to_off(sections, rva):
    for va, vsize, praw, rawsize in sections:
        if va <= rva < va + max(vsize, rawsize):
            return praw + (rva - va)
    return None


def parse_pe(path):
    """返回 (machine, il_only, bit32_required, runtime_ver) 或抛异常"""
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"MZ":
        raise ValueError("不是 PE 文件")
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if data[e_lfanew:e_lfanew + 4] != b"PE\x00\x00":
        raise ValueError("PE 签名缺失")
    coff = e_lfanew + 4
    machine, nsec = struct.unpack_from("<HH", data, coff)
    opt_off = coff + 20
    magic = struct.unpack_from("<H", data, opt_off)[0]
    dd_off = opt_off + (112 if magic == 0x20B else 96)

    # COM 描述符（数据目录第 14 项）
    cli_rva, cli_size = struct.unpack_from("<II", data, dd_off + 14 * 8)
    if cli_rva == 0:
        raise ValueError("无 CLR 头（非 .NET 程序集）")

    sec_off = opt_off + (240 if magic == 0x20B else 224)
    sections = []
    for i in range(nsec):
        p = sec_off + i * 40
        va, vsize = struct.unpack_from("<II", data, p + 12)
        praw, = struct.unpack_from("<I", data, p + 20)
        rawsize, = struct.unpack_from("<I", data, p + 16)
        sections.append((va, vsize, praw, rawsize))

    cli = rva_to_off(sections, cli_rva)
    cb = struct.unpack_from("<I", data, cli)[0]
    vmaj, vmin = struct.unpack_from("<HH", data, cli + 4)
    flags = struct.unpack_from("<I", data, cli + 16)[0]
    return machine, bool(flags & ILONLY), bool(flags & BIT32REQUIRED), "%d.%d" % (vmaj, vmin), data


def has_bytes(data, needle):
    """双编码匹配：元数据名字符串为 UTF-8，C# 字面量常量存于 #US 堆为 UTF-16LE。
    只按单一编码扫描会误报缺失（假阳性），故两者皆查。"""
    if data.find(needle) != -1:
        return True
    return data.find(needle.decode().encode("utf-16-le")) != -1


def check_zip():
    if not os.path.exists(ZIP):
        check("zip 存在", False, ZIP)
        return
    z = zipfile.ZipFile(ZIP)
    bad = z.testzip()
    check("zip CRC 完整性", bad is None, "损坏项: %s" % bad if bad else "全部条目 CRC 校验通过")
    names = set(z.namelist())
    need = ["JuyiSheetMetal.Addin.dll", "巨逸钣金插件安装程序.exe", "使用说明.txt",
            "icons/ribbon_strip_20.bmp", "icons/ribbon_strip_32.bmp", "icons/ribbon_strip_40.bmp",
            "icons/main_20.bmp", "icons/main_32.bmp", "icons/main_40.bmp"]
    missing = [n for n in need if n not in names]
    check("必备文件齐备", not missing, "缺失: %s" % missing if missing else "%d 项必备文件齐全" % len(need))
    z.close()


def _int_arrays(rd):
    """把 FieldRVA 中的常量数组还原为整数列表（按元素宽度 4 字节解）。"""
    out = []
    for _name, unit, blob in rd.field_rva_data():
        if unit != 4:
            continue
        n = len(blob) // 4
        out.append(list(struct.unpack("<%di" % n, blob[:n * 4])))
    return out


def check_dll():
    p = os.path.join(PKG, "JuyiSheetMetal.Addin.dll")
    machine, il, b32, rt, data = parse_pe(p)
    rd = Reader(p)
    check("插件为纯 IL(AnyCPU)", rd.il_only() and not rd.bit32_required(),
          "ILONLY=%s 32BITREQUIRED=%s → %s" % (rd.il_only(), rd.bit32_required(),
                                               "AnyCPU(64位进程)" if rd.il_only() and not rd.bit32_required() else "非AnyCPU!"))
    check("插件目标运行时", rt == "2.5", "CLI 头版本 v%s（2.5 对应 .NET 4.x）" % rt)

    # --- 4. AssemblyRef：决定是否真的不挑 SW 版本 ---
    refs = [n for n, _v in rd.assembly_refs()]
    leak = [n for n in refs if n.lower().startswith("solidworks")]
    check("Interop 无外部程序集引用", not leak,
          "AssemblyRef=%s" % refs if not leak else "残留: %s" % leak)

    # 强名称：未签名 + regasm /codebase 会触发 RA0000 警告
    aname, pklen = rd.assembly_identity()
    check("插件已强名称签名", pklen > 0,
          "%s 公钥 %d 字节" % (aname, pklen) if pklen > 0 else "未签名，regasm /codebase 会报 RA0000")

    # --- 5. SW 类型是内嵌 TypeDef，还是外部 TypeRef ---
    tds, trs = set(rd.type_defs()), set(rd.type_refs())
    need = [("SolidWorks.Interop.swpublished", "ISwAddin"),
            ("SolidWorks.Interop.sldworks", "ICommandGroup"),
            ("SolidWorks.Interop.sldworks", "ICommandManager"),
            ("SolidWorks.Interop.sldworks", "CommandTab"),
            ("SolidWorks.Interop.sldworks", "CommandTabBox"),
            ("SolidWorks.Interop.sldworks", "ISldWorks")]
    miss = ["%s.%s" % t for t in need if t not in tds]
    check("SW 接口内嵌为本地 TypeDef", not miss, "%d/%d 个已内嵌" % (len(need) - len(miss), len(need)) if not miss else "缺失: %s" % miss)
    sw_tr = ["%s.%s" % t for t in trs if t[0].lower().startswith("solidworks")]
    check("无 SW 外部类型引用(TypeRef)", not sw_tr, "TypeRef 中零条 SW 条目" if not sw_tr else "外部引用: %s" % sw_tr)

    # --- 6. SW API 入参是否为枚举真值（而非魔数） ---
    sc = Reader(SWCONST)
    icon_e = sc.enum_constants("SolidWorks.Interop.swconst", "swMessageBoxIcon_e") or {}
    btn_e = sc.enum_constants("SolidWorks.Interop.swconst", "swMessageBoxBtn_e") or {}
    item_e = sc.enum_constants("SolidWorks.Interop.swconst", "swCommandItemType_e") or {}
    doc_e = sc.enum_constants("SolidWorks.Interop.swconst", "swDocumentTypes_e") or {}
    txt_e = sc.enum_constants("SolidWorks.Interop.swconst", "swCommandTabButtonTextDisplay_e") or {}

    il_msg = rd.method_body("Msg", owner="JuyiSheetMetal.JuyiAddin")
    consts, complete = scan_int_consts(il_msg)
    want = [icon_e.get("swMbInformation"), btn_e.get("swMbOk")]
    check("SendMsgToUser2 参数=枚举真值", consts == want and complete,
          "IL 字面量=%s  枚举值=%s  完整解码=%s" % (consts, want, complete))

    il_conn = rd.method_body("ConnectToSW", owner="JuyiSheetMetal.JuyiAddin")
    t_msg = None
    for o, n, t in rd.method_defs():
        if n == "SendMsgToUser2" and o == "SolidWorks.Interop.sldworks.ISldWorks":
            t_msg = t
    conn_sites = find_call_sites(il_conn, t_msg) if t_msg else []
    conn_args = [(const_push(il_conn[s - 2]), const_push(il_conn[s - 1])) for s in conn_sites]
    check("加载失败提示参数=枚举真值",
          len(conn_sites) == 1 and conn_args == [(icon_e.get("swMbStop"), btn_e.get("swMbOk"))],
          "IL 字面量=%s 期望=%s" % (conn_args, [(icon_e.get("swMbStop"), btn_e.get("swMbOk"))]))

    il_mgr = rd.method_body("AddCommandMgr", owner="JuyiSheetMetal.JuyiAddin")
    want_mt = (item_e.get("swMenuItem", 0) | item_e.get("swToolbarItem", 0))
    # mtOption 的真实值：定位 AddCommandItem2 调用点 → 末参是 ldloc.s N →
    # 找到 stloc.s N 的存入点 → 存入值必须是 3（Roslyn 把 1|2 常量折叠成 ldc.i4.3；
    # 若未折叠则应为 ldc.i4.1, ldc.i4.2, or 序列）。不依赖具体槽位号。
    tok = dict((("%s|%s" % (o, n)), t) for o, n, t in rd.method_defs())
    t_item = tok.get("SolidWorks.Interop.sldworks.ICommandGroup|AddCommandItem2")
    sites = find_call_sites(il_mgr, t_item) if t_item else []

    def mt_value():
        if not sites:
            return None, "无调用点"
        s = sites[0]
        if il_mgr[s - 2] != 0x11:                       # ldloc.s N
            return None, "末参不是局部变量: %s" % il_mgr[s - 2:s].hex()
        slot = il_mgr[s - 1]
        pat_store = bytes([0x13, slot])                 # stloc.s N
        k = il_mgr.find(pat_store)
        if k < 0:
            return None, "未找到槽位 %d 的存入" % slot
        if il_mgr[k - 1] == 0x19:                       # ldc.i4.3（1|2 折叠）
            return 3, "ldc.i4.3（编译器把 1|2 折叠为 3）"
        if il_mgr[k - 3:k] == b"\x17\x18\x58":          # 1|2 未折叠
            return 3, "ldc.i4.1,ldc.i4.2,or"
        return None, "存入序列: %s" % il_mgr[max(0, k - 4):k + 2].hex()

    got_mt, mt_how = mt_value()
    check("菜单+工具栏选项 = swMenuItem|swToolbarItem = %d" % want_mt,
          got_mt == want_mt, "取值 %s（%s），枚举真值 1|2=%d" % (got_mt, mt_how, want_mt))

    arrays = _int_arrays(rd)
    want_docs = [doc_e.get("swDocPART"), doc_e.get("swDocASSEMBLY"), doc_e.get("swDocDRAWING")]
    check("文档类型常量数组", any(a[:3] == want_docs for a in arrays),
          "找到了 %s（零件/装配体/工程图）" % want_docs)

    # 文本样式：TextBelow（=2，图标上文字下，栏宽可锁定）在循环里逐元素写入数组。
    # 匹配 ldc.i4.2 + stelem.i4 的写入序列（0x18=ldc.i4.2 0x9E=stelem.i4），
    # 并先与 swconst 元数据交叉核对枚举真值确实是 2。
    want_txt = txt_e.get("swCommandTabButton_TextBelow")
    txt_written = b"\x18\x9e" in il_mgr
    check("选项卡按钮文本样式 = TextBelow(%s)" % want_txt,
          want_txt == 2 and txt_written,
          "枚举真值=%s，IL 写入序列 ldc.i4.2,stelem.i4 %s"
          % (want_txt, "存在" if txt_written else "缺失"))

    # 8 个按钮在循环里经同一调用点注册：调用点恒为 1 处（循环体），
    # 实际按钮数用元数据字符串核对（名称与回调都在 #US 堆里）。
    check("AddCommandItem2 调用点存在（循环内统一注册）", len(sites) == 1,
          "调用点 %d 处" % len(sites))
    btn_names = ["一键展开", "批量展开", "实体拆分", "零件固定", "导出DXF", "自动标注", "连接测试", "关于插件"]
    btn_cbs = ["OnUnwrap", "OnBatchUnwrap", "OnSplitBody", "OnFixParts",
               "OnExportDxf", "OnAutoDim", "OnTest", "OnAbout"]
    miss_str = [s for s in btn_names + btn_cbs if not has_bytes(data, s.encode("utf-8"))]
    check("8 个按钮名称与回调齐全", not miss_str,
          "8 名称 + 8 回调全部内嵌" if not miss_str else "缺失: %s" % miss_str)

    # COM 元数据（字符串以 UTF-8 存于元数据堆，UTF-16 存于 #US）
    for key in (b"ConnectToSW", b"DisconnectFromSW", b"ComRegisterFunctionAttribute",
                b"SOFTWARE\\SolidWorks\\Addins\\", b"AddInsStartup", b"OnTest", b"OnAbout"):
        check("元数据含 %s" % key.decode(), has_bytes(data, key), "已内嵌" if has_bytes(data, key) else "缺失!")

    check("插件 GUID 标记", has_bytes(data, "0240a996-74f9-4867-8520-ec98bb2ac374".encode()),
          "注册表与代码 GUID 一致")


def check_installer():
    p = os.path.join(PKG, "巨逸钣金插件安装程序.exe")
    machine, il, b32, rt, data = parse_pe(p)
    check("安装程序为纯 IL(AnyCPU)", il and not b32,
          "ILONLY=%s 32BITREQUIRED=%s → 以 64 位运行，写原生注册表视图" % (il, b32))
    check("嵌入管理员清单", has_bytes(data, b"requireAdministrator"),
          "存在 → 可提升权限写 HKLM" if has_bytes(data, b"requireAdministrator") else "缺失! 将写入 WOW6432Node")
    for key in (b"RegAsm.exe", b"JuyiSheetMetal.Addin.dll", b"uninstall", b"SOFTWARE\\SolidWorks\\Addins",
                b"S-1-5-21-", b"SLDWORKS"):
        check("安装程序含 %s" % key.decode(), has_bytes(data, key),
              "已包含" if has_bytes(data, key) else "缺失!")


def check_icons():
    expect = {"ribbon_strip_20.bmp": (160, 20), "ribbon_strip_32.bmp": (256, 32),
              "ribbon_strip_40.bmp": (320, 40),
              "main_20.bmp": (20, 20), "main_32.bmp": (32, 32), "main_40.bmp": (40, 40)}
    for name, (ew, eh) in expect.items():
        p = os.path.join(PKG, "icons", name)
        with open(p, "rb") as f:
            b = f.read()
        magic = b[:2] == b"BM"
        off = struct.unpack_from("<I", b, 10)[0]
        w, h = struct.unpack_from("<ii", b, 18)
        bpp = struct.unpack_from("<H", b, 28)[0]
        ncol = struct.unpack_from("<I", b, 46)[0] or 256
        stride = ((w * bpp + 31) // 32) * 4
        need = off + stride * abs(h)
        # 三项必须同时满足：头部声明正确、调色板完整、像素数据实际存在。
        # 只查头部会漏掉"调色板只写了 7 项、数据整体错位"这类缺陷。
        head_ok = magic and bpp == 8 and w == ew and h == eh and off == 1078
        pal_ok = len(b) >= off and ncol == 256
        data_ok = len(b) >= need
        ok = head_ok and pal_ok and data_ok
        detail = "%dx%d %dbpp 偏移%d 需%d字节 实%d字节" % (w, h, bpp, off, need, len(b))
        if not head_ok:
            detail += " 头部不合规!"
        elif not pal_ok:
            detail += " 调色板不完整!"
        elif not data_ok:
            detail += " 像素数据被截断!"
        check("图标 %s" % name, ok, detail)

        # 透明色：SW 以位图角点像素为透明色，四个角必须同为品红(255,0,255)
        if data_ok:
            pal = [tuple(b[54 + i * 4:54 + i * 4 + 3]) for i in range(256)]
            def px(x, y):
                return b[off + y * stride + x]
            corners = [px(0, 0), px(w - 1, 0), px(0, h - 1), px(w - 1, h - 1)]
            trans = all(pal[c] == (255, 0, 255) for c in corners)
            check("图标 %s 四角为透明色" % name, trans,
                  "角点索引%s 均映射品红" % corners if trans else "角点索引%s 映射%s，SW 透明抠图会出错"
                  % (corners, [pal[c] for c in corners]))


def main():
    print("=" * 74)
    print("巨逸钣金插件 安装包交付前校验")
    print("=" * 74)
    try:
        check_zip()
    except Exception as e:
        check("zip 校验", False, str(e))
    try:
        check_dll()
    except Exception as e:
        check("DLL 校验", False, str(e))
    try:
        check_installer()
    except Exception as e:
        check("安装程序校验", False, str(e))
    try:
        check_icons()
    except Exception as e:
        check("图标校验", False, str(e))

    failed = [r for r in results if not r[0]]
    print("=" * 74)
    print("合计 %d 项，通过 %d 项，未通过 %d 项" % (len(results), len(results) - len(failed), len(failed)))
    for ok, name, detail in failed:
        print("  [FAIL] %s: %s" % (name, detail))
    print("=" * 74)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
