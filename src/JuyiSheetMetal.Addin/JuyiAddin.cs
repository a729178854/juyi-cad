// =====================================================================
// 巨逸钣金插件 v0.1 · 加载与界面验证版
//
// 目标：在 SolidWorks 中注册加载，出现「巨逸钣金」命令选项卡与按钮，
//       验证 COM 注册、回调机制、跨版本兼容（Interop 类型内嵌，不锁定
//       SW 版本）。业务功能自 M1 里程碑开始填入。
//
// 技术要点：
//  - 实现 ISwAddin（swpublished），SW 通过 QueryInterface 找到入口
//  - [ComRegisterFunction] 在 regasm 时写入 SW 插件注册表
//  - CommandManager：CreateCommandGroup2 + AddCommandItem2 + CommandTab
//  - 图标：IconList = 按钮条带图（所有按钮横向排布，20/32/40 三种尺寸）
//          MainIconList = 选项卡单图标（尺寸顺序与 IconList 一致）
// =====================================================================
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;
using SolidWorks.Interop.swpublished;

namespace JuyiSheetMetal
{
    [ComVisible(true)]
    [Guid("0240a996-74f9-4867-8520-ec98bb2ac374")]
    [ProgId("JuyiSheetMetal.Addin")]
    public class JuyiAddin : ISwAddin
    {
        private ISldWorks swApp;
        private int cookie;
        private ICommandGroup cmdGroup;

        private const int CmdGroupID = 2;          // 用户自定义命令组 ID，变更会使旧注册表数据失效
                                                   // v0.1 → v0.1.1 由 1 升到 2：命令数量与顺序变了，
                                                   // 必须让 SW 丢弃注册表里缓存的旧命令 ID，否则选项卡空白
        private const string TabTitle = "巨逸钣金"; // 选项卡标题，与 CommandTab 名称一致
        private const string TabTitleLegacy = "巨逸钣金插件 v0.1"; // 早期版本 SW 自动创建的选项卡名，启动时一并清除

        // 功能栏布局：4 个功能栏 × 每栏 2 个按钮，栏宽恒定。
        // 按钮顺序 = AddCommandItem2 调用顺序 = 条带图 ribbon_strip_*.bmp 从左到右的格子顺序。
        // 错一位会全部串位且不报错，改动前先看 assets/ribbon/preview.html 第四节。
        private static readonly string[][] Groups = new string[][]
        {
            new string[] { "一键展开", "OnUnwrap",      "解除压缩并展开当前钣金件（M1 开发中）", "展开当前钣金件" },
            new string[] { "批量展开", "OnBatchUnwrap", "批量展开文件夹/装配体（M1 开发中）",   "批量展开" },
            new string[] { "实体拆分", "OnSplitBody",   "多实体拆分为独立零件（M2 开发中）",    "拆分多实体" },
            new string[] { "零件固定", "OnFixParts",    "固定装配体所有零件（M1 开发中）",      "固定零件" },
            new string[] { "导出DXF",  "OnExportDxf",   "按规则导出展开图 DXF（M1 开发中）",    "导出 DXF" },
            new string[] { "自动标注", "OnAutoDim",     "自动标注（M2 开发中）",                "自动标注" },
            new string[] { "连接测试", "OnTest",        "验证插件加载与回调",                   "连接测试" },
            new string[] { "关于插件", "OnAbout",       "关于巨逸钣金插件",                     "关于" },
        };
        // 数组元素含义（与 AddCommandItem2 元数据参数名一一对应）：
        //   [0] Name  [1] CallbackFunction  [2] HintString（状态栏提示）  [3] ToolTip（悬浮提示）

        // ---------------- 生命周期 ----------------

        public bool ConnectToSW(object ThisSW, int Cookie)
        {
            try
            {
                swApp = (ISldWorks)ThisSW;
                cookie = Cookie;
                Log("插件已连接 SolidWorks，cookie=" + cookie);

                try { swApp.SetAddinCallbackInfo2(0, this, cookie); }
                catch (Exception ex) { Log("SetAddinCallbackInfo2 失败: " + ex.Message); }

                AddCommandMgr();
                return true;
            }
            catch (Exception ex)
            {
                // v0.1 的定位是"验证能否加载"，失败必须让用户看见：
                // 若静默返回 true，界面不会出现且无任何提示，无法区分"没装上"与"装了但报错"。
                Log("ConnectToSW 异常: " + ex);
                string msg = "巨逸钣金插件已连接 SolidWorks，但创建界面失败：\n\n"
                           + ex.Message + "\n\n详细信息见日志:\n" + LogPath();
                try
                {
                    if (swApp != null)
                        swApp.SendMsgToUser2(msg,
                            (int)swMessageBoxIcon_e.swMbStop,   // =4，取自 swconst 枚举，非魔数
                            (int)swMessageBoxBtn_e.swMbOk);     // =2
                }
                catch { /* 连提示都发不出去时，至少日志已在上面落盘 */ }
                return true; // 仍返回 true，避免 SW 弹出"加载项失败"中断启动
            }
        }

        public bool DisconnectFromSW()
        {
            try
            {
                if (swApp != null)
                {
                    ICommandManager cmdMgr = swApp.GetCommandManager(cookie);
                    if (cmdMgr != null) cmdMgr.RemoveCommandGroup(CmdGroupID);
                }
                cmdGroup = null;
            }
            catch (Exception ex) { Log("Disconnect 异常: " + ex.Message); }

            swApp = null;
            GC.Collect();
            GC.WaitForPendingFinalizers();
            GC.Collect();
            GC.WaitForPendingFinalizers();
            Log("插件已断开");
            return true;
        }

        // ---------------- 注册（regasm 时自动调用） ----------------

        [ComRegisterFunction]
        public static void RegisterFunction(Type t)
        {
            try
            {
                using (RegistryKey k = Registry.LocalMachine.CreateSubKey(
                    "SOFTWARE\\SolidWorks\\Addins\\{" + t.GUID.ToString() + "}"))
                {
                    k.SetValue(null, 0);
                    k.SetValue("Title", "巨逸钣金插件");
                    k.SetValue("Description", "巨逸钣金插件 —— 钣金设计效率工具（v0.1 测试版）");
                }
                using (RegistryKey k = Registry.CurrentUser.CreateSubKey(
                    "Software\\SolidWorks\\AddInsStartup\\{" + t.GUID.ToString() + "}"))
                {
                    k.SetValue(null, 1, RegistryValueKind.DWord); // 随 SW 启动自动加载
                }
            }
            catch (Exception ex)
            {
                TryLog("注册失败: " + ex.Message);
            }
        }

        [ComUnregisterFunction]
        public static void UnregisterFunction(Type t)
        {
            try { Registry.LocalMachine.DeleteSubKeyTree("SOFTWARE\\SolidWorks\\Addins\\{" + t.GUID.ToString() + "}", false); }
            catch { }
            try { Registry.CurrentUser.DeleteSubKeyTree("Software\\SolidWorks\\AddInsStartup\\{" + t.GUID.ToString() + "}", false); }
            catch { }
        }

        // ---------------- 命令管理器 UI ----------------

        private void AddCommandMgr()
        {
            ICommandManager cmdMgr = swApp.GetCommandManager(cookie);

            // 读取注册表中已保存的命令 ID，与当前已知 ID 比对，不一致则重建
            int n = Groups.Length;
            int[] knownIDs = new int[n];
            for (int i = 0; i < n; i++) knownIDs[i] = i;

            bool getDataResult = false;
            bool ignorePrevious = false;
            object registryIDs = null;
            try { getDataResult = cmdMgr.GetGroupDataFromRegistry(CmdGroupID, out registryIDs); }
            catch { }
            if (getDataResult && !CompareIDs(registryIDs as int[], knownIDs))
                ignorePrevious = true;

            int cmdGroupErr = 0;
            cmdGroup = cmdMgr.CreateCommandGroup2(CmdGroupID, TabTitle, "巨逸钣金插件", "巨逸钣金插件", -1, ignorePrevious, ref cmdGroupErr);

            // 图标：8 按钮条带图（按功能栏分组顺序，勿用按生成顺序排的 strip_*.bmp）+ 选项卡单图标
            string iconDir = Path.Combine(InstallDir(), "icons");
            cmdGroup.IconList = new string[]
            {
                Path.Combine(iconDir, "ribbon_strip_20.bmp"),
                Path.Combine(iconDir, "ribbon_strip_32.bmp"),
                Path.Combine(iconDir, "ribbon_strip_40.bmp")
            };
            cmdGroup.MainIconList = new string[]
            {
                Path.Combine(iconDir, "main_20.bmp"),
                Path.Combine(iconDir, "main_32.bmp"),
                Path.Combine(iconDir, "main_40.bmp")
            };

            // 菜单项 + 工具栏按钮（swMenuItem=1 | swToolbarItem=2 = 3）
            int mtOption = (int)(swCommandItemType_e.swMenuItem | swCommandItemType_e.swToolbarItem);

            for (int i = 0; i < n; i++)
            {
                // 参数顺序（自 sldworks Interop 元数据核对）：Name, Position, HintString, ToolTip,
                // ImageListIndex, CallbackFunction, EnableMethod, UserID, MenuTBOption
                string[] g = Groups[i];
                int idx = cmdGroup.AddCommandItem2(g[0], -1, g[2], g[3], i, g[1], "", 0, mtOption);
                if (idx != i)
                    Log("AddCommandItem2 返回索引 " + idx + "，预期 " + i + "（" + g[0] + "）");
            }

            cmdGroup.HasToolbar = true;
            cmdGroup.HasMenu = true;
            cmdGroup.Activate();

            // 在零件 / 装配体 / 工程图三种文档的命令选项卡中注册。
            // 无论注册表数据是否匹配都无条件重建选项卡：旧版本残留的选项卡（含 SW 按
            // ToolTip 自动创建的「巨逸钣金插件 v0.1」）内容已失效，呈现为空白，必须移除。
            int[] docTypes = new int[]
            {
                (int)swDocumentTypes_e.swDocPART,
                (int)swDocumentTypes_e.swDocASSEMBLY,
                (int)swDocumentTypes_e.swDocDRAWING
            };

            foreach (int dt in docTypes)
            {
                try
                {
                    // 清掉新旧两个名字的历史选项卡
                    foreach (string tabName in new string[] { TabTitleLegacy, TabTitle })
                    {
                        CommandTab old = cmdMgr.GetCommandTab(dt, tabName);
                        if (old != null) { cmdMgr.RemoveCommandTab(old); }
                    }

                    CommandTab cmdTab = cmdMgr.AddCommandTab(dt, TabTitle);

                    // 4 个功能栏，每栏 2 个按钮，栏内样式统一 TextBelow（=2，图标上文字下，
                    // 按钮宽度只取决于最长一行文字，配合 ≤4 字名称即锁死栏宽 156px）
                    int btnPerBox = 2;
                    for (int b = 0; b * btnPerBox < n; b++)
                    {
                        CommandTabBox box = cmdTab.AddCommandTabBox();
                        int count = Math.Min(btnPerBox, n - b * btnPerBox);
                        int[] ids = new int[count];
                        int[] tt = new int[count];
                        for (int k = 0; k < count; k++)
                        {
                            int i = b * btnPerBox + k;
                            ids[k] = cmdGroup.get_CommandID(i);
                            tt[k] = (int)swCommandTabButtonTextDisplay_e.swCommandTabButton_TextBelow;
                        }
                        box.AddCommands(ids, tt);
                    }
                }
                catch (Exception ex)
                {
                    Log("创建选项卡失败(docType=" + dt + "): " + ex.Message);
                }
            }
            Log("命令管理器 UI 创建完成（8 按钮 / 4 功能栏，TextBelow）");
        }

        private static bool CompareIDs(int[] stored, int[] known)
        {
            if (stored == null) return true; // 读取失败时按匹配处理，避免误重建
            List<int> a = new List<int>(stored); a.Sort();
            List<int> b = new List<int>(known); b.Sort();
            if (a.Count != b.Count) return false;
            for (int i = 0; i < a.Count; i++)
                if (a[i] != b[i]) return false;
            return true;
        }

        // ---------------- 按钮回调（名称与 Groups 表中的 CallbackFunction 一致） ----------------

        public void OnTest()
        {
            Msg("巨逸钣金插件已加载，API 回调正常！\n\n版本 0.1.0 测试版");
        }

        public void OnAbout()
        {
            string ver = "";
            try { ver = swApp.RevisionNumber(); } catch { }
            Msg("巨逸钣金插件 v0.1.0 测试版\n\n"
                + "当前 SolidWorks 版本: " + (string.IsNullOrEmpty(ver) ? "未知" : ver) + "\n"
                + "安装路径: " + InstallDir());
        }

        // 以下为业务占位回调：v0.1 只验证界面与回调链路，M1/M2 起填入真实逻辑
        public void OnUnwrap()      { Msg("「一键展开」将在 M1 里程碑提供（调用原生 Flat-Pattern）。"); }
        public void OnBatchUnwrap() { Msg("「批量展开」将在 M1 里程碑提供（文件夹/装配体/多实体批量）。"); }
        public void OnSplitBody()   { Msg("「实体拆分」将在 M2 里程碑提供。"); }
        public void OnFixParts()    { Msg("「零件固定」将在 M1 里程碑提供。"); }
        public void OnExportDxf()   { Msg("「导出DXF」将在 M1 里程碑提供（图层映射 + 命名规则）。"); }
        public void OnAutoDim()     { Msg("「自动标注」将在 M2 里程碑提供。"); }

        // ---------------- 工具 ----------------

        private void Msg(string text)
        {
            // 使用 swconst 类型化枚举，避免硬编码魔数（猜错即编译失败，可确定性校验）
            try
            {
                swApp.SendMsgToUser2(text,
                    (int)swMessageBoxIcon_e.swMbInformation,
                    (int)swMessageBoxBtn_e.swMbOk);
            }
            catch { Log(text); }
        }

        private static string LogPath()
        {
            string dir = Path.Combine(
                System.Environment.GetFolderPath(System.Environment.SpecialFolder.ApplicationData),
                "JuyiSheetMetal");
            try { Directory.CreateDirectory(dir); } catch { }
            return Path.Combine(dir, "log.txt");
        }

        private static void TryLog(string text)
        {
            try { File.AppendAllText(LogPath(), DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + text + System.Environment.NewLine); }
            catch { }
        }

        private void Log(string text)
        {
            TryLog(text);
        }

        private static string InstallDir()
        {
            try { return Path.GetDirectoryName(typeof(JuyiAddin).Assembly.Location); }
            catch { return System.AppDomain.CurrentDomain.BaseDirectory; }
        }
    }
}
