# src/ · 源码总览

四个项目，依赖方向单向不可逆：

```
JuyiSheetMetal.Addin       COM 边界层，SW 直接加载
        │
        ▼
JuyiSheetMetal.SwInterop   SW API 封装层，隔离 COM 细节
        │
        ▼
JuyiSheetMetal.Core        纯业务逻辑层，不依赖 SW，可单元测试

JuyiSheetMetal.Tests       只测 Core 层
```

## 各层一句话定位

| 项目 | 定位 | 能引用 |
| --- | --- | --- |
| `Addin` | SW 加载入口，建 UI、分发命令 | SwInterop、Core |
| `SwInterop` | 封装 SW API，处理 COM 生命周期 | Core |
| `Core` | 工艺规则与纯计算，护城河 | 无（不得引用 SW） |
| `Tests` | 单元测试 | Core |

## 为什么这么分

`Core` 不碰 SolidWorks 是整个设计的核心。好处：

1. **能单元测试** —— 不用启动 SW 就能验证工艺规则，这在钣金这种参数密集的场景是刚需
2. **能移植** —— 将来支持其他 CAD 只需重写 `SwInterop`
3. **能维护** —— 工艺规则集中，厂内工程师也能看懂参与

代价是多一层 DTO 转换的样板代码，但相比收益完全值得。

## 解决方案文件

`src/JuyiSheetMetal.sln`（M0 阶段创建），注意：
- 所有项目平台目标统一 **x64**
- 所有项目目标框架统一 **.NET Framework 4.8**
- `Addin` 项目勾选「为 COM 互操作注册」
