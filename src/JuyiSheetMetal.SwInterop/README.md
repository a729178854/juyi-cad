# JuyiSheetMetal.SwInterop · SW API 封装层

把 COM 的丑陋细节（VARIANT、BSTR、引用计数、错误码）挡在这一层，上层只见干净的方法签名。

## 职责

- 封装所有 SW API 调用
- **统一处理 COM 对象释放**
- 把 SW 对象转成 `Core.Models` 里的 DTO

## 目录

```
SheetMetal/   展开、拆图、特征识别、切割清单、组件与实体遍历
Drawing/      工程图创建、视图布局、标注、图框标题栏
Export/       DXF / DWG / PDF / STEP 导出
```

## COM 释放规范（强制）

每个获取 COM 对象的方法都必须用 `try/finally` 配对释放：

```csharp
object[] bodies = null;
try
{
    bodies = (object[])part.GetBodies2((int)swBodyType_e.swSolidBody);
    foreach (IBody2 body in bodies)
        result.Add(BodyToDto(body));   // 读数据后立即转 DTO
}
finally
{
    if (bodies != null)
        foreach (var b in bodies)
            if (b != null) Marshal.ReleaseComObject(b);
}
```

不释放的后果：SW 越用越卡，最终随机崩溃，且极难定位。

## 线程约束

SW 的 COM 对象是单线程套间（STA）。后台线程里**绝对不能**直接调用 SW API，所有 COM 调用必须回到主线程。长任务的正确做法是：后台做纯计算，涉及 SW 的操作调度回主线程。
