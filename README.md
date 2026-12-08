# 巨逸钣金插件（JuyiSheetMetal）

面向钣金设计 / 拆图 / 工艺整理场景的 SolidWorks 插件。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![.NET Framework](https://img.shields.io/badge/.NET%20Framework-4.8-blue.svg)](https://dotnet.microsoft.com/)
[![Platform](https://img.shields.io/badge/platform-x64-lightgrey.svg)](#)

| 项 | 值 |
| --- | --- |
| 插件显示名 | 巨逸钣金插件 |
| 程序集前缀 | `JuyiSheetMetal` |
| 项目根目录 | 建议放在**纯英文路径**下（规避 MSBuild / regasm 编码问题） |
| 技术栈 | C# · .NET Framework 4.8 · x64 · xCAD.NET |
| 宿主 | SolidWorks 2020 – 2026 |

## 获取代码

```bash
git clone https://github.com/a729178854/juyi-cad.git
cd juyi-cad
```

## 为什么根目录用英文

MSBuild、regasm、VS 项目模板在中文路径下容易出现编码异常，尤其后期要做 MSI 打包时问题会放大。插件对外显示名称保持中文，写在 `AssemblyInfo.cs` 的 `Title` 里，用户看到的仍是「巨逸钣金插件」。

## 目录总览

```
JuyiSheetMetal/
├── docs/            项目文档：计划 / 架构 / 约束 / API 速查
├── src/             源码，按依赖方向分四层
│   ├── JuyiSheetMetal.Addin/       COM 边界层，SW 直接加载的入口
│   ├── JuyiSheetMetal.SwInterop/   SW API 封装层，隔离 COM 细节
│   ├── JuyiSheetMetal.Core/        纯业务逻辑层，不依赖 SW，可单元测试
│   └── JuyiSheetMetal.Tests/       单元测试
├── data/            工艺数据库（折弯系数 / 压铆件库 / 材料），业务护城河
├── templates/       工程图模板、DXF 图层映射、属性模板
├── samples/         测试用钣金模型（覆盖各种边界情况）
├── tools/           注册 / 打包 / 构建脚本
├── build/           编译输出（不入库）
└── reference/       竞品分析、API 文档离线副本、参考资料
```

## 依赖方向（不可反向）

```
Addin  ──→  SwInterop  ──→  Core
                              ↑
                         不依赖 SolidWorks
```

`Core` 层不引用任何 SolidWorks 程序集。这样工艺规则、几何计算可以脱离 SW 单独跑测试，将来移植到其他 CAD 平台也只需重写 `SwInterop` 层。

## 快速开始

```bash
# 1. 安装 xCAD 模板（一次性）
dotnet new install Xarial.XCad.Templates

# 2. 编译（Release / x64，需管理员权限以便自动注册 COM）
msbuild src/JuyiSheetMetal.sln /p:Configuration=Release /p:Platform=x64

# 3. 手动注册（编译未自动注册时）
tools/register.bat

# 4. 卸载注册
tools/unregister.bat
```

调试方式：生成后在 VS 里「调试 → 附加到进程 → SLDWORKS.exe」。SolidWorks 官方已不支持调试模式加载 DLL，务必用附加进程方式。

## 当前状态

- [x] 项目结构与技术选型
- [x] 分阶段开发计划（见 `docs/01-项目计划.md`）
- [ ] 开发环境搭建与 Hello World
- [ ] M1 里程碑功能

详细计划与验收标准见 [`docs/01-项目计划.md`](docs/01-项目计划.md)。

## 许可

本项目采用 [MIT License](LICENSE) 开源。
