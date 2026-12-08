// =====================================================================
// 巨逸钣金插件 · 安装核心逻辑
//
// 与界面无关：WPF 主窗口与 /silent 命令行模式共用同一套实现，
// 保证「点按钮」与「无人值守部署」的行为完全一致。
//
// 注册表要点：
//  HKLM\SOFTWARE\SolidWorks\Addins\{GUID}          —— 让 SW 发现插件
//  HKCU\Software\SolidWorks\AddInsStartup\{GUID}   —— 让 SW 启动时自动加载
//  安装程序带 requireAdministrator 清单，提权后 Registry.CurrentUser 指向
//  被提权到的账户，因此必须向所有已加载的用户配置单元补写启动项。
// =====================================================================
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using Microsoft.Win32;

namespace JuyiSheetMetal.Installer
{
    /// <summary>单个步骤的执行状态。界面用图标 + 文字表示，不单靠颜色传递含义。</summary>
    public enum StepStatus { Pending, Running, Ok, Fail, Warn }

    public sealed class StepItem : System.ComponentModel.INotifyPropertyChanged
    {
        private StepStatus _status = StepStatus.Pending;
        private string _detail = "";

        public StepItem(string name) { Name = name; }

        public string Name { get; private set; }

        public StepStatus Status
        {
            get { return _status; }
            set { _status = value; Raise("Status"); }
        }

        public string Detail
        {
            get { return _detail; }
            set { _detail = value; Raise("Detail"); }
        }

        public event System.ComponentModel.PropertyChangedEventHandler PropertyChanged;

        private void Raise(string p)
        {
            var h = PropertyChanged;
            if (h != null) h(this, new System.ComponentModel.PropertyChangedEventArgs(p));
        }
    }

    public sealed class EnvInfo
    {
        public string SolidWorksVersions = "(未检测到)";
        public bool SolidWorksFound;
        public bool SolidWorksRunning;
        public bool Installed;
        public bool StartupEnabled;
        public string InstallPath = "";
        public bool Elevated;
    }

    public sealed class OpResult
    {
        public bool Ok;
        public string Headline = "";
        public string Detail = "";
    }

    public sealed class InstallerEngine
    {
        public const string AddinGuid = "0240a996-74f9-4867-8520-ec98bb2ac374";
        public const string DirName = "JuyiSheetMetal";
        public const string DllName = "JuyiSheetMetal.Addin.dll";
        public const string ProductVersion = "0.1.0";

        private const string RegAsmRelPath = @"Microsoft.NET\Framework64\v4.0.30319\RegAsm.exe";
        private const string SwAddinsKey = @"SOFTWARE\SolidWorks\Addins\{" + AddinGuid + "}";
        private const string StartupRel = @"Software\SolidWorks\AddInsStartup\{" + AddinGuid + "}";

        public event EventHandler<string> Logged;

        public static readonly string[] InstallSteps = {
            "检测运行环境", "部署程序文件", "注册 COM 组件", "写入自动加载项", "校验安装结果"
        };

        public static readonly string[] UninstallSteps = {
            "检测运行环境", "注销 COM 组件", "清理注册表", "删除程序文件", "校验卸载结果"
        };

        private void Log(string text)
        {
            var h = Logged;
            if (h != null) h(this, DateTime.Now.ToString("HH:mm:ss") + "  " + text);
        }

        // ---------------------------------------------------- 路径与环境
        public static string SourceDir()
        {
            return AppDomain.CurrentDomain.BaseDirectory;
        }

        public static string TargetDir()
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), DirName);
        }

        private static string RegAsmPath()
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), RegAsmRelPath);
        }

        private static string LogPath()
        {
            string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "JuyiSheetMetal");
            try { Directory.CreateDirectory(dir); } catch { }
            return Path.Combine(dir, "install.log");
        }

        public void AppendLog(string text)
        {
            try { File.AppendAllText(LogPath(), DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + text + Environment.NewLine); }
            catch { }
        }

        /// <summary>已加载的「真实用户」配置单元 SID（排除 _Classes 与系统 SID）。</summary>
        private static List<string> LoadedUserSids()
        {
            var sids = new List<string>();
            foreach (string s in Registry.Users.GetSubKeyNames())
            {
                if (!s.StartsWith("S-1-5-21-", StringComparison.OrdinalIgnoreCase)) continue;
                if (s.EndsWith("_Classes", StringComparison.OrdinalIgnoreCase)) continue;
                sids.Add(s);
            }
            return sids;
        }

        /// <summary>把 SID 翻译成「域名\用户」，便于界面直接读出是谁。</summary>
        private static string HiveLabel(string sid)
        {
            try
            {
                using (RegistryKey k = Registry.Users.OpenSubKey(sid + "\\Volatile Environment"))
                {
                    if (k != null)
                    {
                        string user = k.GetValue("USERNAME") as string;
                        string domain = k.GetValue("USERDOMAIN") as string;
                        if (!string.IsNullOrEmpty(user))
                            return (string.IsNullOrEmpty(domain) ? "" : domain + "\\") + user;
                    }
                }
            }
            catch { }
            return sid;
        }

        /// <summary>
        /// 从注册表子键名里抽出 4 位年份。
        /// 实机子键名形如 "SolidWorks 2024" / "SOLIDWORKS 2022"，也可能直接就是 "2024"；
        /// 而 "Addins"、"AddInsStartup"、"Licenses" 这类非版本键应当被跳过。
        /// </summary>
        private static string ExtractYear(string name)
        {
            for (int i = 0; i + 4 <= name.Length; i++)
            {
                char a = name[i], b = name[i + 1];
                bool head = (a == '1' && b == '9') || (a == '2' && b == '0');
                if (head && char.IsDigit(name[i + 2]) && char.IsDigit(name[i + 3]))
                    return name.Substring(i, 4);
            }
            return null;
        }

        // ---------------------------------------------------- 环境检测
        public EnvInfo Probe()
        {
            var e = new EnvInfo { InstallPath = TargetDir() };

            // SolidWorks 安装记录
            // 版本子键名并不统一，实机上见过 "SolidWorks 2020"、"SOLIDWORKS 2022"、
            // "SolidWorks 2024" 三种写法，所以从子键名里抽取 4 位年份，而不是按前缀匹配。
            e.SolidWorksVersions = "(未检测到)";
            try
            {
                var years = new List<string>();
                foreach (string baseKey in new[] { "SOFTWARE\\SolidWorks", "SOFTWARE\\WOW6432Node\\SolidWorks" })
                {
                    using (RegistryKey k = Registry.LocalMachine.OpenSubKey(baseKey))
                    {
                        if (k == null) continue;
                        foreach (string s in k.GetSubKeyNames())
                        {
                            string y = ExtractYear(s);
                            if (y != null && !years.Contains(y)) years.Add(y);
                        }
                    }
                }
                years.Sort();
                if (years.Count > 0)
                {
                    e.SolidWorksVersions = string.Join(" / ", years.ToArray());
                    e.SolidWorksFound = true;
                }
            }
            catch { }

            try
            {
                foreach (Process p in Process.GetProcesses())
                {
                    try { if (p.ProcessName.Equals("SLDWORKS", StringComparison.OrdinalIgnoreCase)) { e.SolidWorksRunning = true; break; } }
                    catch { }
                }
            }
            catch { }

            e.Installed = File.Exists(Path.Combine(TargetDir(), DllName));
            e.StartupEnabled = false;
            foreach (string sid in LoadedUserSids())
            {
                if (Registry.Users.OpenSubKey(sid + "\\" + StartupRel) != null) { e.StartupEnabled = true; break; }
            }

            try
            {
                var id = System.Security.Principal.WindowsIdentity.GetCurrent();
                e.Elevated = new System.Security.Principal.WindowsPrincipal(id)
                    .IsInRole(System.Security.Principal.WindowsBuiltInRole.Administrator);
            }
            catch { }

            return e;
        }

        // ---------------------------------------------------- 安装
        public OpResult Install(IList<StepItem> steps)
        {
            var r = new OpResult();
            var sb = new StringBuilder();

            // --- 0 检测运行环境
            steps[0].Status = StepStatus.Running;
            var env = Probe();
            if (!env.Elevated) { steps[0].Status = StepStatus.Fail; steps[0].Detail = "当前不是管理员权限，无法写入 HKLM"; r.Headline = "需要管理员权限"; r.Detail = "请右键以管理员身份重新运行本程序。"; return r; }
            if (env.SolidWorksRunning) { steps[0].Status = StepStatus.Warn; steps[0].Detail = "SolidWorks 正在运行，建议关闭后安装"; Log("警告: SolidWorks 正在运行"); }
            else steps[0].Status = StepStatus.Ok;
            if (steps[0].Status == StepStatus.Ok) steps[0].Detail = "SolidWorks " + env.SolidWorksVersions;

            string srcDll = Path.Combine(SourceDir(), DllName);
            if (!File.Exists(srcDll))
            {
                steps[0].Status = StepStatus.Fail;
                steps[0].Detail = "同目录下缺少 " + DllName;
                r.Headline = "安装包不完整";
                r.Detail = "请解压完整压缩包后重试（安装程序、DLL、icons 需在同一目录）。";
                return r;
            }
            if (!env.SolidWorksFound) Log("提示: 未检测到 SolidWorks 安装记录");

            // --- 1 部署文件
            steps[1].Status = StepStatus.Running;
            string dst = TargetDir();
            try
            {
                Directory.CreateDirectory(dst);
                File.Copy(srcDll, Path.Combine(dst, DllName), true);
                string srcIcons = Path.Combine(SourceDir(), "icons");
                int n = 0;
                if (Directory.Exists(srcIcons))
                {
                    string dstIcons = Path.Combine(dst, "icons");
                    Directory.CreateDirectory(dstIcons);
                    foreach (string f in Directory.GetFiles(srcIcons))
                    {
                        File.Copy(f, Path.Combine(dstIcons, Path.GetFileName(f)), true);
                        n++;
                    }
                }
                try { File.Copy(Assembly.GetExecutingAssembly().Location, Path.Combine(dst, "uninstall.exe"), true); } catch { }
                steps[1].Status = n > 0 ? StepStatus.Ok : StepStatus.Warn;
                steps[1].Detail = dst + (n > 0 ? "（含 " + n + " 个图标）" : "（未找到 icons 目录）");
                Log("部署完成: " + dst + " 图标 " + n + " 个");
            }
            catch (Exception ex)
            {
                steps[1].Status = StepStatus.Fail; steps[1].Detail = ex.Message;
                r.Headline = "文件部署失败"; r.Detail = ex.Message; return r;
            }

            // --- 2 注册 COM
            steps[2].Status = StepStatus.Running;
            string regasm = RegAsmPath();
            if (!File.Exists(regasm))
            {
                steps[2].Status = StepStatus.Fail; steps[2].Detail = "未找到 " + regasm;
                r.Headline = "缺少 .NET Framework 4.x"; r.Detail = "未找到 RegAsm 工具，请先安装 .NET Framework 4.8。"; return r;
            }
            string outText;
            int code = Run(regasm, "/codebase \"" + Path.Combine(dst, DllName) + "\"", out outText);
            if (code != 0)
            {
                steps[2].Status = StepStatus.Fail; steps[2].Detail = "RegAsm 退出码 " + code;
                r.Headline = "COM 注册失败"; r.Detail = outText; return r;
            }
            steps[2].Status = StepStatus.Ok;
            steps[2].Detail = outText.IndexOf("RA0000", StringComparison.Ordinal) >= 0 ? "成功（含未签名警告）" : "成功";
            Log("RegAsm /codebase → exit 0");

            // --- 3 写入自动加载项
            steps[3].Status = StepStatus.Running;
            var enabled = new List<string>();
            using (RegistryKey k = Registry.CurrentUser.CreateSubKey(StartupRel))
                k.SetValue(null, 1, RegistryValueKind.DWord);
            foreach (string sid in LoadedUserSids())
            {
                try
                {
                    using (RegistryKey k = Registry.Users.CreateSubKey(sid + "\\" + StartupRel))
                        k.SetValue(null, 1, RegistryValueKind.DWord);
                    enabled.Add(HiveLabel(sid));
                }
                catch (Exception ex) { Log("写入配置单元失败 " + sid + ": " + ex.Message); }
            }
            steps[3].Status = enabled.Count > 0 ? StepStatus.Ok : StepStatus.Fail;
            steps[3].Detail = enabled.Count > 0 ? string.Join("、", enabled.ToArray()) : "未能写入任何用户配置单元";
            if (enabled.Count == 0) { r.Headline = "自动加载项写入失败"; r.Detail = "所有用户配置单元均写入失败。"; return r; }

            // --- 4 校验
            steps[4].Status = StepStatus.Running;
            bool swKey = Registry.LocalMachine.OpenSubKey(SwAddinsKey) != null;
            int hiveCount = 0;
            foreach (string sid in LoadedUserSids())
                if (Registry.Users.OpenSubKey(sid + "\\" + StartupRel) != null) hiveCount++;

            r.Ok = swKey && hiveCount > 0;
            steps[4].Status = r.Ok ? StepStatus.Ok : StepStatus.Fail;
            steps[4].Detail = string.Format("SW 插件注册表:{0}  自动加载账户:{1} 个",
                swKey ? "已写入" : "缺失", hiveCount);
            r.Headline = r.Ok ? "安装完成" : "安装未通过校验";
            r.Detail = r.Ok
                ? "请打开（或重启）SolidWorks，在命令管理器右侧找到「巨逸钣金」选项卡。"
                : "HKLM 插件注册表或自动加载项缺失，SolidWorks 启动时不会加载本插件。";
            Log("校验: swKey=" + swKey + " hives=" + hiveCount);
            return r;
        }

        // ---------------------------------------------------- 卸载
        public OpResult Uninstall(IList<StepItem> steps)
        {
            var r = new OpResult();
            string dst = TargetDir();
            string dstDll = Path.Combine(dst, DllName);

            // --- 0 检测
            steps[0].Status = StepStatus.Running;
            var env = Probe();
            if (!env.Elevated) { steps[0].Status = StepStatus.Fail; steps[0].Detail = "当前不是管理员权限"; r.Headline = "需要管理员权限"; r.Detail = "请右键以管理员身份重新运行本程序。"; return r; }
            if (!env.Installed) { steps[0].Status = StepStatus.Warn; steps[0].Detail = "未检测到已安装的插件文件"; }
            else steps[0].Status = StepStatus.Ok;
            if (env.SolidWorksRunning) { steps[0].Status = StepStatus.Warn; steps[0].Detail = "SolidWorks 正在运行，文件可能无法删除"; }
            else if (steps[0].Status == StepStatus.Ok) steps[0].Detail = "已安装，SolidWorks 未运行";

            // --- 1 注销 COM
            steps[1].Status = StepStatus.Running;
            if (File.Exists(dstDll))
            {
                string regasm = RegAsmPath();
                string outText;
                int code = Run(regasm, "/unregister \"" + dstDll + "\"", out outText);
                steps[1].Status = code == 0 ? StepStatus.Ok : StepStatus.Fail;
                steps[1].Detail = code == 0 ? "已注销" : "RegAsm 退出码 " + code + "\n" + outText;
                if (code != 0) { r.Headline = "COM 注销失败"; r.Detail = outText; return r; }
            }
            else { steps[1].Status = StepStatus.Warn; steps[1].Detail = "插件文件不存在，跳过"; }

            // --- 2 清理注册表
            steps[2].Status = StepStatus.Running;
            int cleaned = 0;
            try { Registry.CurrentUser.DeleteSubKeyTree(StartupRel, false); cleaned++; } catch { }
            foreach (string sid in LoadedUserSids())
            {
                try { Registry.Users.DeleteSubKeyTree(sid + "\\" + StartupRel, false); cleaned++; } catch { }
            }
            try { Registry.LocalMachine.DeleteSubKeyTree(SwAddinsKey, false); cleaned++; } catch { }
            steps[2].Status = StepStatus.Ok;
            steps[2].Detail = "清理 " + cleaned + " 处注册表项";
            Log("注册表清理 " + cleaned + " 处");

            // --- 3 删除文件（跳过自身：uninstall.exe 可能正从该目录运行）
            steps[3].Status = StepStatus.Running;
            string self = Assembly.GetExecutingAssembly().Location;
            int removed = 0;
            var left = new List<string>();
            if (Directory.Exists(dst))
            {
                foreach (string f in Directory.GetFiles(dst, "*", SearchOption.AllDirectories))
                {
                    if (string.Equals(f, self, StringComparison.OrdinalIgnoreCase)) { left.Add(f); continue; }
                    try { File.Delete(f); removed++; } catch { left.Add(f); }
                }
            }
            steps[3].Status = left.Count == 0 ? StepStatus.Ok : StepStatus.Warn;
            steps[3].Detail = left.Count == 0 ? "已删除 " + removed + " 个文件" : "已删除 " + removed + " 个，剩余 " + left.Count + " 个被占用";
            if (left.Count == 0)
            {
                try { Directory.Delete(dst, true); } catch { }
            }

            // --- 4 校验
            steps[4].Status = StepStatus.Running;
            r.Ok = Registry.LocalMachine.OpenSubKey(SwAddinsKey) == null && !File.Exists(dstDll);
            steps[4].Status = r.Ok ? StepStatus.Ok : StepStatus.Fail;
            steps[4].Detail = string.Format("HKLM 插件键:{0}  插件文件:{1}",
                Registry.LocalMachine.OpenSubKey(SwAddinsKey) == null ? "已清除" : "仍存在",
                File.Exists(dstDll) ? "仍存在" : "已删除");
            r.Headline = r.Ok ? "卸载完成" : "卸载未通过校验";
            r.Detail = r.Ok ? "重新打开 SolidWorks 即生效。" : "仍有残留，请关闭 SolidWorks 后重试。";
            return r;
        }

        // ---------------------------------------------------- 工具
        private static int Run(string exe, string args, out string output)
        {
            var psi = new ProcessStartInfo(exe, args);
            psi.UseShellExecute = false;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.CreateNoWindow = true;
            using (Process p = Process.Start(psi))
            {
                string o = p.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
                p.WaitForExit();
                output = o;
                return p.ExitCode;
            }
        }

        public static void OpenFolder(string path)
        {
            try
            {
                if (Directory.Exists(path)) Process.Start("explorer.exe", path);
            }
            catch { }
        }
    }
}
