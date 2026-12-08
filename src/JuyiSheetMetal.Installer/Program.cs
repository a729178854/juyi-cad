// =====================================================================
// 巨逸钣金插件 安装程序 · 入口
//
// 两种运行方式，共用同一套 InstallerEngine：
//   1. 双击运行                      打开统一界面（安装 / 卸载 在同一个窗口内）
//   2. <程序> /silent [install|uninstall]
//                                    无人值守部署，结果写入 install.log，
//                                    成功退出码 0，失败退出码 1
//
// 说明：本程序带 requireAdministrator 清单，提权后 Registry.CurrentUser 指向
// 被提权到的账户，因此启动项会向所有已加载的用户配置单元补写（见 InstallerEngine）。
// =====================================================================
using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Threading;

namespace JuyiSheetMetal.Installer
{
    static class Program
    {
        [STAThread]
        static int Main(string[] args)
        {
            bool silent = false;
            string verb = null;

            foreach (string a in args)
            {
                if (a == "/silent" || a == "/s" || a == "/quiet" || a == "/q" || a == "-q")
                    silent = true;
                else if (a.Equals("install", StringComparison.OrdinalIgnoreCase))
                    verb = "install";
                else if (a.Equals("uninstall", StringComparison.OrdinalIgnoreCase))
                    verb = "uninstall";
            }

            if (silent) return RunSilent(verb ?? "install");

            // 图形界面：安装与卸载同屏，不再拆成两个入口
            Application app = new Application();
            app.ShutdownMode = ShutdownMode.OnMainWindowClose;
            app.DispatcherUnhandledException += OnUnhandled;

            MainWindow win = new MainWindow();
            app.MainWindow = win;
            win.Show();
            app.Run();
            return 0;
        }

        /// <summary>无人值守模式：不弹任何窗口，全部落到日志 + 退出码。</summary>
        static int RunSilent(string verb)
        {
            bool install = !verb.Equals("uninstall", StringComparison.OrdinalIgnoreCase);
            InstallerEngine engine = new InstallerEngine();
            List<StepItem> steps = new List<StepItem>();
            string[] names = install ? InstallerEngine.InstallSteps : InstallerEngine.UninstallSteps;
            foreach (string n in names) steps.Add(new StepItem(n));

            engine.AppendLog("===== 静默" + (install ? "安装" : "卸载") + " =====");
            OpResult r = install ? engine.Install(steps) : engine.Uninstall(steps);

            foreach (StepItem s in steps)
            {
                engine.AppendLog("  [" + s.Status + "] " + s.Name
                    + (string.IsNullOrEmpty(s.Detail) ? "" : "  " + s.Detail));
            }
            engine.AppendLog((install ? "安装" : "卸载") + "结果: " + r.Headline + "  " + r.Detail);
            return r.Ok ? 0 : 1;
        }

        static void OnUnhandled(object sender, DispatcherUnhandledExceptionEventArgs e)
        {
            try
            {
                new InstallerEngine().AppendLog("界面未处理异常: " + e.Exception);
            }
            catch { }

            System.Windows.MessageBox.Show(
                "程序出现异常：\n\n" + e.Exception.Message + "\n\n详细信息已写入 install.log。",
                "巨逸钣金插件",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
            e.Handled = true;
        }
    }
}
