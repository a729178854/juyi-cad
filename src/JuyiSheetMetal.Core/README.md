# JuyiSheetMetal.Core · 纯业务逻辑层

**铁律：本层不得引用任何 `SolidWorks.Interop.*` 程序集。**

违反这条，单元测试失效、跨平台复用失效，整个分层设计的意义就没了。

## 职责

- 工艺规则：折弯系数选取、孔分类、工艺路线判定、DFM 校验
- 数据模型：钣金件 DTO、孔特征、工艺项、BOM 行
- 纯计算：几何数学、命名规则、单位换算、展开长度校核

## 数据边界

`SwInterop` 传给本层的必须是**纯数据 DTO**（定义在 `Models/`），不能是 `IFeature`、`IBody2` 这类 COM 接口。

```
错误：  Core.Rules.Analyze(IFeature feat)
正确：  Core.Rules.Analyze(HoleFeatureDto dto)
```

## 目录

```
Models/   钣金件 DTO、孔特征、工艺项、BOM 行
Rules/    折弯系数规则、孔分类规则、工艺路线规则、DFM 校验规则 ← 护城河
Utils/    纯数学几何计算、命名规则、单位换算
```

## 为什么必须隔离

1. **可测试**：不启动 SolidWorks 就能跑单元测试，开发效率天差地别
2. **可移植**：将来若要支持其他 CAD，只需重写 `SwInterop` 层
3. **可维护**：工艺规则集中在一处，厂内工程师也能看懂和参与维护
