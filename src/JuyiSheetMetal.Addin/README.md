# JuyiSheetMetal.Addin · COM 边界层

SolidWorks 直接加载的程序集。整个解决方案里**唯一**允许出现 `[ComVisible(true)]` 的项目。

## 职责

- 插件注册 / 卸载（注册表写入）
- 创建菜单、工具栏、命令组、TaskPane
- 命令分发到 `SwInterop` 层
- WPF 用户控件宿主

## 不做什么

- 不写业务逻辑
- 不直接调 SW API 做复杂操作（交给 `SwInterop`）
- 不持有 COM 对象长期引用

## 目录

```
Properties/   AssemblyInfo.cs（ComVisible、Guid、Title="巨逸钣金插件"、版本号）
Commands/     命令枚举与点击处理器
Services/     应用级服务：日志、配置读写、批量任务调度
Views/        WPF UserControl，TaskPane 内容
Resources/    图标资源：16/20/32/40/64/96 六种尺寸
```

## 图标规格

SW 命令图标需要提供多个尺寸，缺尺寸会导致高 DPI 下图标模糊。建议一次备齐 16、20、32、40、64、96 六种。
