# -*- coding: utf-8 -*-
"""纯 Python 的 CLI 元数据读取器（自包含，不依赖 dotnet / 任何第三方库）。

用途：对"不挑 SW 版本"这一核心主张做确定性判定。
  - 读 AssemblyRef 表：判断运行时是否真的不引用任何 SolidWorks 程序集
  - 读 TypeDef / TypeRef 表：判断 SW 接口是"内嵌为本地类型"还是"外部引用"
  - 读 Constant 表：读出内嵌枚举成员的真实数值（验证调用参数，杜绝魔数猜测）

实现依据 ECMA-335 II.24（元数据物理布局）与 II.22（各表 schema）。
"""
import struct

# ---------------------------------------------------------------- 表 schema
# 列类型：('u8',) ('u16',) ('u32',) ('str',) ('guid',) ('blob',) ('tbl', T) ('coded', NAME)
TABLES = {
    0x00: [("u16",), ("str",), ("guid",), ("guid",), ("guid",)],                       # Module
    0x01: [("coded", "ResolutionScope"), ("str",), ("str",)],                          # TypeRef
    0x02: [("u32",), ("str",), ("str",), ("coded", "TypeDefOrRef"),
           ("tbl", 0x04), ("tbl", 0x06)],                                              # TypeDef
    0x03: [("tbl", 0x04)],                                                             # FieldPtr
    0x04: [("u16",), ("str",), ("blob",)],                                             # Field
    0x05: [("tbl", 0x06)],                                                             # MethodPtr
    0x06: [("u32",), ("u16",), ("u16",), ("str",), ("blob",), ("tbl", 0x08)],          # MethodDef
    0x07: [("tbl", 0x08)],                                                             # ParamPtr
    0x08: [("u16",), ("u16",), ("str",)],                                              # Param
    0x09: [("tbl", 0x02), ("coded", "TypeDefOrRef")],                                  # InterfaceImpl
    0x0A: [("coded", "MemberRefParent"), ("str",), ("blob",)],                         # MemberRef
    0x0B: [("u8",), ("u8",), ("coded", "HasConstant"), ("blob",)],                     # Constant
    0x0C: [("coded", "HasCustomAttribute"), ("coded", "CustomAttributeType"),
           ("blob",)],                                                                 # CustomAttribute
    0x0D: [("coded", "HasFieldMarshal"), ("blob",)],                                   # FieldMarshal
    0x0E: [("u16",), ("coded", "HasDeclSecurity"), ("blob",)],                         # DeclSecurity
    0x0F: [("u16",), ("u32",), ("tbl", 0x02)],                                         # ClassLayout
    0x10: [("u32",), ("tbl", 0x04)],                                                   # FieldLayout
    0x11: [("blob",)],                                                                 # StandAloneSig
    0x12: [("tbl", 0x02), ("tbl", 0x14)],                                              # EventMap
    0x13: [("tbl", 0x14)],                                                             # EventPtr
    0x14: [("u16",), ("str",), ("coded", "TypeDefOrRef")],                             # Event
    0x15: [("tbl", 0x02), ("tbl", 0x17)],                                              # PropertyMap
    0x16: [("tbl", 0x17)],                                                             # PropertyPtr
    0x17: [("u16",), ("str",), ("blob",)],                                             # Property
    0x18: [("u16",), ("tbl", 0x06), ("coded", "HasSemantics")],                        # MethodSemantics
    0x19: [("tbl", 0x02), ("coded", "MethodDefOrRef"), ("coded", "MethodDefOrRef")],   # MethodImpl
    0x1A: [("str",)],                                                                  # ModuleRef
    0x1B: [("blob",)],                                                                 # TypeSpec
    0x1C: [("u16",), ("coded", "MemberForwarded"), ("str",), ("tbl", 0x1A)],           # ImplMap
    0x1D: [("u32",), ("tbl", 0x04)],                                                   # FieldRVA
    0x20: [("u32",), ("u16",), ("u16",), ("u16",), ("u16",), ("u32",),
           ("blob",), ("str",), ("str",)],                                             # Assembly
    0x21: [("u32",)],                                                                  # AssemblyProcessor
    0x22: [("u32",), ("u32",), ("u32",)],                                              # AssemblyOS
    0x23: [("u16",), ("u16",), ("u16",), ("u16",), ("u32",), ("blob",),
           ("str",), ("str",), ("blob",)],                                             # AssemblyRef
    0x24: [("u32",), ("tbl", 0x23)],                                                   # AssemblyRefProcessor
    0x25: [("u32",), ("u32",), ("u32",), ("tbl", 0x23)],                               # AssemblyRefOS
    0x26: [("u32",), ("str",), ("blob",)],                                             # File
    0x27: [("u32",), ("u32",), ("str",), ("str",), ("coded", "Implementation")],       # ExportedType
    0x28: [("u32",), ("u32",), ("str",), ("coded", "Implementation")],                 # ManifestResource
    0x29: [("tbl", 0x02), ("tbl", 0x02)],                                              # NestedClass
    0x2A: [("u16",), ("u16",), ("coded", "TypeOrMethodDef"), ("str",)],                # GenericParam
    0x2B: [("coded", "MethodDefOrRef"), ("blob",)],                                    # MethodSpec
    0x2C: [("tbl", 0x2A), ("coded", "TypeDefOrRef")],                                  # GenericParamConstraint
}

# 编码索引的 tag 位数及其覆盖的表集合
CODED = {
    "TypeDefOrRef":       (2, [0x02, 0x01, 0x1B]),
    "HasConstant":        (2, [0x04, 0x08, 0x17]),
    "HasCustomAttribute": (5, [0x06, 0x04, 0x01, 0x02, 0x08, 0x09, 0x0A, 0x00, 0x0E,
                               0x17, 0x14, 0x11, 0x1A, 0x1B, 0x20, 0x23, 0x26, 0x27,
                               0x28, 0x2A, 0x2C, 0x2B]),
    "HasFieldMarshal":    (1, [0x04, 0x08]),
    "HasDeclSecurity":    (2, [0x02, 0x06, 0x20]),
    "MemberRefParent":    (3, [0x02, 0x01, 0x1A, 0x06, 0x1B]),
    "HasSemantics":       (1, [0x14, 0x17]),
    "MethodDefOrRef":     (1, [0x06, 0x0A]),
    "MemberForwarded":    (1, [0x04, 0x06]),
    "Implementation":     (2, [0x26, 0x23, 0x27]),
    "CustomAttributeType": (3, [None, None, 0x06, 0x0A, None]),
    "ResolutionScope":    (2, [0x00, 0x1A, 0x23, 0x01]),
    "TypeOrMethodDef":    (1, [0x02, 0x06]),
}

# Constant.Type 的元素类型码 → (字节数, struct 格式)
CONST_FMT = {0x02: (1, "<B"), 0x04: (1, "<b"), 0x05: (1, "<B"), 0x06: (2, "<h"),
             0x07: (2, "<H"), 0x08: (4, "<i"), 0x09: (4, "<I"), 0x0A: (8, "<q"),
             0x0B: (8, "<Q"), 0x0C: (4, "<f"), 0x0D: (8, "<d")}


class MetaError(Exception):
    pass


def _sections(data, e_lfanew):
    coff = e_lfanew + 4
    nsec = struct.unpack_from("<H", data, coff + 2)[0]
    opt_off = coff + 20
    magic = struct.unpack_from("<H", data, opt_off)[0]
    sec_off = opt_off + (240 if magic == 0x20B else 224)
    out = []
    for i in range(nsec):
        p = sec_off + i * 40
        va, vsize = struct.unpack_from("<II", data, p + 12)
        praw, = struct.unpack_from("<I", data, p + 20)
        rawsize, = struct.unpack_from("<I", data, p + 16)
        out.append((va, max(vsize, rawsize), praw))
    return opt_off, magic, out


def _rva2off(sections, rva):
    for va, size, praw in sections:
        if va <= rva < va + size:
            return praw + (rva - va)
    raise MetaError("RVA 0x%X 无法映射到文件偏移" % rva)


class Reader(object):
    """解析一个 .NET 程序集的元数据表。"""

    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        d = self.data
        if d[:2] != b"MZ":
            raise MetaError("不是 PE 文件")
        e_lfanew = struct.unpack_from("<I", d, 0x3C)[0]
        if d[e_lfanew:e_lfanew + 4] != b"PE\0\0":
            raise MetaError("PE 签名缺失")
        opt_off, magic, sections = _sections(d, e_lfanew)
        self.sections = sections
        self.machine, = struct.unpack_from("<H", d, e_lfanew + 4)

        dd_off = opt_off + (112 if magic == 0x20B else 96)
        cli_rva, = struct.unpack_from("<I", d, dd_off + 14 * 8)
        if cli_rva == 0:
            raise MetaError("无 CLR 头（非 .NET 程序集）")
        cli = _rva2off(sections, cli_rva)
        self.cli_flags, = struct.unpack_from("<I", d, cli + 16)
        md_rva, = struct.unpack_from("<I", d, cli + 8)
        self._init_metadata(_rva2off(sections, md_rva))

    # ---------------------------------------------------------- 元数据根/流
    def _init_metadata(self, off):
        d = self.data
        if struct.unpack_from("<I", d, off)[0] != 0x424A5342:
            raise MetaError("元数据签名 BSJB 缺失")
        vlen, = struct.unpack_from("<I", d, off + 12)
        p = off + 16 + ((vlen + 3) & ~3)          # 版本字符串按 4 字节对齐
        nstreams, = struct.unpack_from("<H", d, p + 2)
        p += 4                                    # Flags(2) + Streams(2)
        self.streams = {}
        for _ in range(nstreams):
            soff, ssize = struct.unpack_from("<II", d, p)
            p += 8
            end = d.index(b"\0", p)
            name = d[p:end].decode("ascii")
            p = off + (((end + 1 - off) + 3) & ~3)  # 流名按 4 字节对齐（相对元数据根）
            self.streams[name] = (off + soff, ssize)
        if "#~" not in self.streams and "#-" not in self.streams:
            raise MetaError("未找到表流")
        self._init_heaps()
        self._init_tables()

    def _init_heaps(self):
        d = self.data
        self.strbuf = None
        if "#Strings" in self.streams:
            o, s = self.streams["#Strings"]
            self.strbuf = d[o:o + s]
        self.blobbuf = None
        if "#Blob" in self.streams:
            o, s = self.streams["#Blob"]
            self.blobbuf = d[o:o + s]

    def _str(self, idx):
        if self.strbuf is None:
            raise MetaError("无 #Strings 堆")
        end = self.strbuf.index(b"\0", idx)
        return self.strbuf[idx:end].decode("utf-8", "replace")

    def _blob(self, idx):
        if self.blobbuf is None:
            raise MetaError("无 #Blob 堆")
        b0 = self.blobbuf[idx]
        if b0 & 0x80 == 0:
            ln, p = b0, idx + 1
        elif b0 & 0xC0 == 0x80:
            ln, p = ((b0 & 0x3F) << 8) | self.blobbuf[idx + 1], idx + 2
        else:
            ln = ((b0 & 0x1F) << 24) | (self.blobbuf[idx + 1] << 16) | \
                 (self.blobbuf[idx + 2] << 8) | self.blobbuf[idx + 3]
            p = idx + 4
        return self.blobbuf[p:p + ln]

    # ------------------------------------------------------------ 表头解析
    def _init_tables(self):
        d = self.data
        key = "#~" if "#~" in self.streams else "#-"
        base, _ = self.streams[key]
        p = base
        p += 4                      # Reserved
        p += 2                      # Major/Minor
        heapsizes = d[p]
        p += 1
        p += 1                      # Reserved
        valid, = struct.unpack_from("<Q", d, p)
        p += 8
        p += 8                      # Sorted
        self.heap_str = 4 if heapsizes & 0x01 else 2
        self.heap_guid = 4 if heapsizes & 0x02 else 2
        self.heap_blob = 4 if heapsizes & 0x04 else 2

        self.rows = [0] * 64
        for i in range(64):
            if valid & (1 << i):
                self.rows[i], = struct.unpack_from("<I", d, p)
                p += 4
        if heapsizes & 0x80:        # ExtraData
            p += 4

        # 列宽
        self.colsize = {}
        for tid, cols in TABLES.items():
            w = []
            for c in cols:
                if c[0] == "u8":
                    w.append(1)
                elif c[0] == "u16":
                    w.append(2)
                elif c[0] == "u32":
                    w.append(4)
                elif c[0] == "str":
                    w.append(self.heap_str)
                elif c[0] == "guid":
                    w.append(self.heap_guid)
                elif c[0] == "blob":
                    w.append(self.heap_blob)
                elif c[0] == "tbl":
                    w.append(2 if self.rows[c[1]] < 65536 else 4)
                elif c[0] == "coded":
                    tag, tabs = CODED[c[1]]
                    mx = max([self.rows[t] for t in tabs if t is not None] + [0])
                    w.append(2 if mx < (1 << (16 - tag)) else 4)
            self.colsize[tid] = w
        self.rowsize = {t: sum(w) for t, w in self.colsize.items()}

        # 未知表不得出现在 AssemblyRef(0x23) 之前，否则偏移计算失真
        for i in range(64):
            if self.rows[i] and i < 0x23 and i not in TABLES:
                raise MetaError("存在未知表 0x%02X 位于 AssemblyRef 之前，无法安全解析" % i)

        # 各表起始偏移（按表号升序排列）
        self.tstart = {}
        cur = p
        for i in range(64):
            if self.rows[i]:
                if i in TABLES:
                    self.tstart[i] = cur
                    cur += self.rowsize[i] * self.rows[i]
                else:
                    self.tstart[i] = cur   # 未知表：仅登记起点，不可读取

    def _cell(self, tid, row, col):
        """取指定表 0-based 行、0-based 列的原始整数值。"""
        w = self.colsize[tid]
        off = self.tstart[tid] + self.rowsize[tid] * row + sum(w[:col])
        sz = w[col]
        d = self.data
        if sz == 1:
            return d[off]
        if sz == 2:
            return struct.unpack_from("<H", d, off)[0]
        return struct.unpack_from("<I", d, off)[0]

    def _decoded(self, tid, row, col):
        """解码编码索引，返回 (tag, row_index_1based)。"""
        kind = TABLES[tid][col]
        raw = self._cell(tid, row, col)
        if kind[0] != "coded":
            return None
        tag, tabs = CODED[kind[1]]
        return raw & ((1 << tag) - 1), raw >> tag

    # ------------------------------------------------------------ 对外接口
    def il_only(self):
        return bool(self.cli_flags & 0x00000001)

    def bit32_required(self):
        return bool(self.cli_flags & 0x00000002)

    def assembly_identity(self):
        """返回 (程序集名, 公钥字节数)。公钥非空即表示已强名称签名。"""
        if not self.rows[0x20]:
            return None, 0
        name = self._str(self._cell(0x20, 0, 7))
        pk = self._blob(self._cell(0x20, 0, 6))
        # 标准公钥首字节为 0x00 04 24 00（SigAlgId/HashAlgId 头），其后为 160 位公钥
        return name, len(pk)

    def assembly_refs(self):
        out = []
        for r in range(self.rows[0x23]):
            out.append((self._str(self._cell(0x23, r, 6)),
                        "%d.%d.%d.%d" % (self._cell(0x23, r, 0), self._cell(0x23, r, 1),
                                         self._cell(0x23, r, 2), self._cell(0x23, r, 3))))
        return out

    def type_defs(self):
        out = []
        for r in range(self.rows[0x02]):
            out.append((self._str(self._cell(0x02, r, 2)), self._str(self._cell(0x02, r, 1))))
        return out

    def type_refs(self):
        out = []
        for r in range(self.rows[0x01]):
            out.append((self._str(self._cell(0x01, r, 2)), self._str(self._cell(0x01, r, 1))))
        return out

    def member_refs(self):
        """返回 (成员名, 元数据令牌)；令牌用于在 IL 中定位调用点。"""
        out = []
        for r in range(self.rows[0x0A]):
            out.append((self._str(self._cell(0x0A, r, 1)), 0x0A000000 | (r + 1)))
        return out

    def field_rva_data(self):
        """读 FieldRVA 表：返回 (字段名, 初始值字节)。

        这是常量数组（如 int[]{1,2,3}）在程序集中的原始内存映像，
        无需反汇编即可确定性读出数组内容。长度由相邻字段 RVA 之差确定。
        """
        rec = []
        for r in range(self.rows[0x1D]):
            rva = self._cell(0x1D, r, 0)
            fr = self._cell(0x1D, r, 1)                       # Field 行号(1-based)
            fname = self._str(self._cell(0x04, fr - 1, 1))
            sig = self._blob(self._cell(0x04, fr - 1, 2))
            elem = sig[2] if len(sig) > 2 else None           # SZARRAY 的元素类型码
            rec.append([rva, fname, {0x08: 4, 0x09: 4, 0x06: 2, 0x0E: 2}.get(elem, 4)])
        rec.sort()
        out = []
        for i, (rva, fname, unit) in enumerate(rec):
            nxt = rec[i + 1][0] if i + 1 < len(rec) else rva + 64
            size = max(0, nxt - rva)
            out.append((fname, unit, self.data[_rva2off(self.sections, rva):
                                               _rva2off(self.sections, rva) + size]))
        return out

    def method_defs(self):
        """返回 (声明类型全名, 方法名, 令牌)。类型名用于消歧（SW 接口内嵌后方法同名很常见）。"""
        out = []
        for r in range(self.rows[0x02]):
            ns = self._str(self._cell(0x02, r, 2))
            tn = self._str(self._cell(0x02, r, 1))
            full = (ns + "." + tn) if ns else tn
            first = self._cell(0x02, r, 5)
            last = self._cell(0x02, r + 1, 5) if r + 1 < self.rows[0x02] else self.rows[0x06] + 1
            for mr in range(first - 1, min(last - 1, self.rows[0x06])):
                out.append((full, self._str(self._cell(0x06, mr, 3)), 0x06000000 | (mr + 1)))
        return out

    def enum_constants(self, namespace, name):
        """返回内嵌枚举的成员名 → 数值。找不到该类型返回 None。"""
        target = None
        for r in range(self.rows[0x02]):
            if (self._str(self._cell(0x02, r, 2)), self._str(self._cell(0x02, r, 1))) == (namespace, name):
                target = r
                break
        if target is None:
            return None
        first = self._cell(0x02, target, 4)
        last = self._cell(0x02, target + 1, 4) if target + 1 < self.rows[0x02] else self.rows[0x04] + 1
        # 字段名
        fnames = {}
        for fr in range(first - 1, min(last - 1, self.rows[0x04])):
            fnames[fr + 1] = self._str(self._cell(0x04, fr, 1))
        # 常量值：Constant.Parent 为 HasConstant(0=Field)
        out = {}
        for cr in range(self.rows[0x0B]):
            etype = self._cell(0x0B, cr, 0)
            tag, rid = self._decoded(0x0B, cr, 2)
            if tag != 0 or rid not in fnames:
                continue
            fmt = CONST_FMT.get(etype)
            if not fmt:
                continue
            blob = self._blob(self._cell(0x0B, cr, 3))
            if len(blob) < fmt[0]:
                continue
            out[fnames[rid]] = struct.unpack(fmt[1], blob[:fmt[0]])[0]
        return out


    # ------------------------------------------------------------ 方法 IL
    def owner_of_method(self, mrow):
        """返回声明该 MethodDef(0-based 行号) 的类型全名。"""
        rid = mrow + 1
        for r in range(self.rows[0x02]):
            first = self._cell(0x02, r, 5)
            last = self._cell(0x02, r + 1, 5) if r + 1 < self.rows[0x02] else self.rows[0x06] + 1
            if first <= rid < last:
                ns = self._str(self._cell(0x02, r, 2))
                tn = self._str(self._cell(0x02, r, 1))
                return (ns + "." + tn) if ns else tn
        raise MetaError("方法行 %d 无归属类型" % mrow)

    def method_body(self, name, owner=None):
        """返回指定方法的 IL 字节序列。owner 为声明类型全名时用于消歧；找不到返回 None。"""
        for r in range(self.rows[0x06]):
            if self._str(self._cell(0x06, r, 3)) != name:
                continue
            if owner is not None:
                try:
                    if self.owner_of_method(r) != owner:
                        continue
                except MetaError:
                    continue
            rva = self._cell(0x06, r, 0)
            if rva == 0:
                continue
            d = self.data
            off = _rva2off(self.sections, rva)
            b = d[off]
            if (b & 3) == 2:                                   # tiny 头
                size, start = b >> 2, off + 1
            elif (b & 3) == 3:                                 # fat 头
                size, start = struct.unpack_from("<I", d, off + 4)[0], off + 12
            else:
                raise MetaError("未知方法体头 0x%02X" % b)
            return d[start:start + size]
        return None


def _build_optable():
    t = {}
    for op in range(0x00, 0x0E):
        t[op] = 0              # nop / ldarg.0-3 / ldloc.0-3 / stloc.0-3
    for op in range(0x0E, 0x14):
        t[op] = 1              # ldarg.s / ldarga.s / starg.s / ldloc.s / ldloca.s / stloc.s
    t[0x14] = 0                # ldnull
    t[0x15] = 0                # ldc.i4.m1
    for op in range(0x16, 0x1F):
        t[op] = 0              # ldc.i4.0 .. ldc.i4.8
    t[0x1F] = 1                # ldc.i4.s
    t[0x20] = 4                # ldc.i4
    t[0x21] = 8                # ldc.i8
    t[0x22] = 4                # ldc.r4
    t[0x23] = 8                # ldc.r8
    t[0x25] = 0                # dup
    t[0x26] = 0                # pop
    t[0x2A] = 0                # ret
    for op in range(0x2B, 0x38):
        t[op] = 1              # br.s / brfalse.s / brtrue.s / b*.s
    for op in range(0x38, 0x45):
        t[op] = 4              # br / brfalse / brtrue / b* 长形式
    for op in (0x28, 0x29, 0x27, 0x6F, 0x73, 0x74, 0x75, 0x79, 0x7B, 0x7C, 0x7D,
               0x7E, 0x7F, 0x80, 0x81, 0x8C, 0x8D, 0x8F, 0xA5, 0xD0, 0xDD):
        t[op] = 4              # call / callvirt / newobj / ldfld / ldstr 等
    t[0x72] = 4                # ldstr
    t[0x7A] = 0                # throw
    t[0xDC] = 0                # endfinally
    t[0xDE] = 1                # leave.s
    return t


_IL_OPS = _build_optable()


def scan_int_consts(il):
    """扫描 IL，返回 (压入的 32 位整数常量列表, 是否解码到方法末尾)。

    complete=False 表示遇到未收录操作码而中断——此时结果不完整，
    调用方不得据其下结论（宁可少报，不可编造）。
    """
    out, i, n = [], 0, len(il)
    while i < n:
        op = il[i]
        if op not in _IL_OPS:
            return out, False
        size = _IL_OPS[op]
        if 0x16 <= op <= 0x1E:
            out.append(op - 0x16)
        elif op == 0x15:
            out.append(-1)
        elif op == 0x1F:
            out.append(struct.unpack_from("<b", il, i + 1)[0])
        elif op == 0x20:
            out.append(struct.unpack_from("<i", il, i + 1)[0])
        i += 1 + size
    return out, True


# call(0x28) / callvirt(0x6F) / newobj(0x73)：操作数均为 4 字节令牌
CALL_OPS = (0x28, 0x6F, 0x73)


def find_call_sites(il, token):
    """定位 IL 中所有以该元数据令牌为操作数的调用指令，返回其指令起始偏移。"""
    tb = struct.pack("<I", token)
    sites, i = [], 0
    while True:
        j = il.find(tb, i)
        if j < 0 or j == 0:
            break
        if il[j - 1] in CALL_OPS:
            sites.append(j - 1)
        i = j + 1
    return sites


def const_push(op):
    """把 ldc.i4 系列操作码还原为常量；非整数入栈指令返回 None。"""
    if 0x16 <= op <= 0x1E:
        return op - 0x16
    if op == 0x15:
        return -1
    return None


if __name__ == "__main__":
    import sys
    rd = Reader(sys.argv[1])
    print("AssemblyRef:")
    for n, v in rd.assembly_refs():
        print("   %s %s" % (n, v))
    print("TypeDef 总数: %d" % len(rd.type_defs()))
    print("TypeRef:")
    for ns, n in rd.type_refs():
        print("   %s.%s" % (ns, n))
    if len(sys.argv) > 2:
        ns, tn = sys.argv[2].rsplit(".", 1)
        print("枚举 %s: %s" % (sys.argv[2], rd.enum_constants(ns, tn)))
