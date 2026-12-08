// =====================================================================
// 主界面逻辑
//
// 原则：
//  · 所有安装/卸载动作都走 InstallerEngine，与 /silent 命令行共用同一实现
//  · 耗时操作放后台线程，界面通过 Dispatcher 更新，避免假死
//  · 每一步的状态与详情都落盘到 install.log，便于事后定位
// =====================================================================
using System;
using System.Collections.ObjectModel;
using System.IO;
using System.Threading;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace JuyiSheetMetal.Installer
{
    public partial class MainWindow : Window
    {
        private readonly InstallerEngine _engine = new InstallerEngine();
        private readonly ObservableCollection<StepItem> _steps = new ObservableCollection<StepItem>();
        private bool _busy;

        public MainWindow()
        {
            InitializeComponent();
            StepList.ItemsSource = _steps;
            _engine.Logged += OnEngineLog;
            VersionTag.Text = "v" + InstallerEngine.ProductVersion;
            SetSteps(InstallerEngine.InstallSteps);
            LoadEnv();
        }

        // -------------------------------------------------- 环境
        private void LoadEnv()
        {
            EnvInfo e = _engine.Probe();

            EnvSw.Text = e.SolidWorksFound ? e.SolidWorksVersions : "未检测到安装记录";
            EnvSw.Foreground = e.SolidWorksFound
                ? (Brush)FindResource("TextBrush")
                : (Brush)FindResource("AmberBrush");

            EnvState.Text = e.Installed ? "已安装" : "未安装";
            StateDot.Fill = e.Installed
                ? (Brush)FindResource("GreenBrush")
                : (Brush)FindResource("TextMutedBrush");

            EnvPath.Text = e.InstallPath;
            EnvPath.ToolTip = e.InstallPath;

            WarnStrip.Visibility = e.SolidWorksRunning ? Visibility.Visible : Visibility.Collapsed;

            BtnInstall.Content = e.Installed ? "重新安装" : "安装";
            BtnUninstall.IsEnabled = e.Installed && !_busy;
            BtnOpenFolder.IsEnabled = Directory.Exists(e.InstallPath) && !_busy;

            ActionHint.Text = e.Installed
                ? "插件已安装。可在下方一键卸载，或重新安装以覆盖现有文件。"
                : "安装后请重启 SolidWorks，在命令管理器右侧找到「巨逸钣金」选项卡。";
        }

        private void SetSteps(string[] names)
        {
            _steps.Clear();
            foreach (string n in names) _steps.Add(new StepItem(n));
        }

        private void OnEngineLog(object sender, string line)
        {
            AppendLog(line);
        }

        private void AppendLog(string line)
        {
            Action a = delegate
            {
                LogText.AppendText(line + Environment.NewLine);
                LogText.ScrollToEnd();
            };
            if (Dispatcher.CheckAccess()) a();
            else Dispatcher.Invoke(a);
        }

        // -------------------------------------------------- 操作
        private void RunOperation(bool install)
        {
            if (_busy) return;
            _busy = true;
            SetBusy(true);
            ResultBanner.Visibility = Visibility.Collapsed;

            SetSteps(install ? InstallerEngine.InstallSteps : InstallerEngine.UninstallSteps);
            SetFooter(install ? "正在安装…" : "正在卸载…", "GoldBrush");

            ThreadPool.QueueUserWorkItem(delegate
            {
                OpResult r = install ? _engine.Install(_steps) : _engine.Uninstall(_steps);
                _engine.AppendLog((install ? "安装" : "卸载") + "结果: " + r.Headline + " " + r.Detail);
                Dispatcher.Invoke(new Action(delegate
                {
                    _busy = false;
                    SetBusy(false);
                    ShowResult(r);
                    LoadEnv();
                }));
            });
        }

        private void SetBusy(bool busy)
        {
            BtnInstall.IsEnabled = !busy;
            BtnUninstall.IsEnabled = !busy;
            BtnOpenFolder.IsEnabled = !busy;
            Cursor = busy ? Cursors.Wait : Cursors.Arrow;
        }

        private void ShowResult(OpResult r)
        {
            bool ok = r.Ok;
            ResultBanner.Background = new SolidColorBrush((Color)ColorConverter.ConvertFromString(ok ? "#14261E" : "#2A151A"));
            ResultBanner.BorderBrush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(ok ? "#2C5A45" : "#5A2B34"));
            ResultHeadline.Foreground = (Brush)FindResource(ok ? "GreenBrush" : "RedBrush");
            ResultHeadline.Text = r.Headline;
            ResultDetail.Text = r.Detail;
            ResultBanner.Visibility = Visibility.Visible;
            SetFooter(r.Headline, ok ? "GreenBrush" : "RedBrush");
        }

        private void SetFooter(string text, string brushKey)
        {
            FooterStatus.Text = text;
            FooterDot.Fill = (Brush)FindResource(brushKey);
        }

        // -------------------------------------------------- 事件
        private void OnInstall(object sender, RoutedEventArgs e) { RunOperation(true); }

        private void OnUninstall(object sender, RoutedEventArgs e)
        {
            // 卸载不可逆，给一次带后果说明的确认；默认焦点落在「取消」
            MessageBoxResult m = System.Windows.MessageBox.Show(
                "将卸载「巨逸钣金插件」：\n\n· 注销 COM 组件\n· 清除 SolidWorks 插件注册表\n· 删除 " + InstallerEngine.TargetDir() + "\n\n卸载后 SolidWorks 中不再出现「巨逸钣金」选项卡。",
                "确认卸载",
                MessageBoxButton.OKCancel,
                MessageBoxImage.Warning,
                MessageBoxResult.Cancel);
            if (m != MessageBoxResult.OK) return;
            RunOperation(false);
        }

        private void OnOpenFolder(object sender, RoutedEventArgs e) { InstallerEngine.OpenFolder(InstallerEngine.TargetDir()); }

        private void OnToggleLog(object sender, RoutedEventArgs e)
        {
            bool show = LogBox.Visibility != Visibility.Visible;
            LogBox.Visibility = show ? Visibility.Visible : Visibility.Collapsed;
            BtnToggleLog.Content = show ? "运行日志  ▴" : "运行日志  ▾";
        }

        private void OnDragWindow(object sender, MouseButtonEventArgs e)
        {
            if (e.ButtonState == MouseButtonState.Pressed) DragMove();
        }

        private void OnMinimize(object sender, RoutedEventArgs e) { WindowState = WindowState.Minimized; }

        private void OnClose(object sender, RoutedEventArgs e)
        {
            if (_busy)
            {
                System.Windows.MessageBox.Show("操作正在进行中，请等待完成后再关闭。", "巨逸钣金插件",
                    MessageBoxButton.OK, MessageBoxImage.Information);
                return;
            }
            Close();
        }
    }
}
