# 钣金插件 API 速查

> 接口名按 API 文档整理，**实际签名与可用性请在你本机 SW 版本的 API Help 中逐个核对**。
> 不同大版本有微调，首次使用前建议写个 VBA 宏先验证行为。

## 一、钣金特征与参数

| 用途 | 接口 / 常量 |
| --- | --- |
| 平板型式（展开）数据 | `IFlatPatternFeatureData`（取固定面 `FixedFace`） |
| 单折弯数据 | `IOneBendFeatureData`（角度、半径、K 因子 / 折弯系数） |
| 折弯集合 | `IBendsFeatureData` |
| 钣金特征通用数据 | `ISheetMetalFeatureData` |
| 折弯半径 | `swUserPreferenceDoubleValue_e.swSheetMetalBendRadius` |
| K 因子 | `swUserPreferenceDoubleValue_e.swSheetMetalKFactor` |
| 折弯允许量 | `swUserPreferenceDoubleValue_e.swSheetMetalBendAllowance` |

## 二、钣金建模（专项工具用）

| 功能 | 方法 |
| --- | --- |
| 基体法兰 | `IFeatureManager::InsertSheetMetalBaseFlange2` |
| 边线法兰 | `IFeatureManager::InsertSheetMetalEdgeFlange2` |
| 褶边 | `IFeatureManager::InsertSheetMetalHem` |
| 放样折弯 | `IFeatureManager::InsertSheetMetalLoftedBend` |
| 斜接法兰 | `IFeatureManager::InsertSheetMetalMiterFlange` |
| 绘制的折弯 | `IFeatureManager::InsertSheetMetalSketchBend` |
| 转换到钣金 | `IFeatureManager::InsertSheetMetalConvertToSheetMetal` |

## 三、遍历与识别

| 用途 | 方法 |
| --- | --- |
| 装配体组件 | `IAssemblyDoc::GetComponents(false)` |
| 组件对应文档 | `IComponent2::GetModelDoc2` |
| 零件实体列表 | `IPartDoc::GetBodies2((int)swBodyType_e.swSolidBody)` |
| 实体上的特征 | `IBody2::GetFeatures` |
| **特征类型判别** | `IFeature::GetTypeName` |
| 自定义属性 | `IModelDocExtension::get_CustomPropertyManager` |

`GetTypeName` 是特征识别的入口，钣金相关常见返回：

| 返回值 | 含义 |
| --- | --- |
| `FlatPattern` | 平板型式（展开） |
| `SheetMetal` | 钣金特征 |
| `Bends` | 折弯 |
| `CutListFolder` | 切割清单 |
| `SMBaseFlange` | 基体法兰 |

## 四、切割清单与 BOM

| 用途 | 接口 |
| --- | --- |
| 实体文件夹 | `IBodyFolder` |
| 切割清单项 | `ICutListItem` |
| 清单项属性 | `ICutListItem::GetCustomPropertyManager` |

## 五、导出

| 用途 | 方法 |
| --- | --- |
| 通用另存 | `IModelDocExtension::SaveAs` |
| 工程图导出 DWG | `IPartDoc::ExportToDWG2`（工程图适用） |
| 钣金展开导出 DXF | 选中平板型式特征后 `SaveAs` 到 DXF（**导出选项需实测确认**） |

DXF 导出有个已知坑：SW「系统选项 → 导出 → DXF/DWG」的图层映射如果开着但没配置，导出的打标、注释图层会全是白色。插件导出前需显式处理这个开关，或在文档中提示用户。

## 六、实用常量

| 常量 | 说明 |
| --- | --- |
| `swBodyType_e.swSolidBody` | 实体类型筛选 |
| `swComponentSuppressionState_e` | 组件压缩状态枚举（解压缩功能核心） |
| `swFeatureSuppressionAction_e` | 特征压缩操作枚举 |
| `swCommandItemType_e` | 命令项类型（工具栏 / 菜单） |

## 七、待验证清单

以下点在开发前必须实测确认，不要想当然：

- [ ] 展开后 DXF 导出的完整参数组合与图层行为
- [ ] 多实体零件在不同配置下的展开稳定性
- [ ] 放样折弯 / 小圆弧钣金件的展开边界
- [ ] 压缩状态枚举在你目标 SW 版本中的具体取值
- [ ] TaskPane 中 WPF UserControl 的 COM 可见性要求
