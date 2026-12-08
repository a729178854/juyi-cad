// 决定性判定：插件 DLL 的 SolidWorks Interop 类型到底是「内嵌副本(TypeIdentifier)」
// 还是「外部依赖(仅 TypeRef)」。这决定运行时是否需要 SolidWorks 文件在场。
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

string path = args[0];
using FileStream fs = File.OpenRead(path);
using PEReader pe = new PEReader(fs);
MetadataReader md = pe.GetMetadataReader();

Console.WriteLine("=== AssemblyRef（元数据引用，含内嵌程序集也会保留） ===");
foreach (AssemblyReferenceHandle h in md.AssemblyReferences)
{
    AssemblyReference ar = md.GetAssemblyReference(h);
    Console.WriteLine("  " + md.GetString(ar.Name));
}

Console.WriteLine();
Console.WriteLine("=== 目标类型是否为本地 TypeDef + TypeIdentifier（内嵌） ===");
string[] targets = { "ISwAddin", "ICommandManager", "ICommandGroup", "CommandTab", "CommandTabBox", "ISldWorks", "swCommandItemType_e", "swDocumentTypes_e" };
Dictionary<string, string> found = new();
foreach (TypeDefinitionHandle h in md.TypeDefinitions)
{
    TypeDefinition td = md.GetTypeDefinition(h);
    string name = md.GetString(td.Name);
    if (!targets.Contains(name)) continue;
    bool typeIdent = false;
    foreach (CustomAttributeHandle ca in td.GetCustomAttributes())
    {
        CustomAttribute attr = md.GetCustomAttribute(ca);
        if (attr.Constructor.Kind != HandleKind.MemberReference) continue;
        MemberReference mr = md.GetMemberReference((MemberReferenceHandle)attr.Constructor);
        if (mr.Parent.Kind != HandleKind.TypeReference) continue;
        TypeReference tr = md.GetTypeReference((TypeReferenceHandle)mr.Parent);
        if (md.GetString(tr.Name).Contains("TypeIdentifier")) typeIdent = true;
    }
    found[name] = typeIdent ? "内嵌(TypeIdentifier 确认)" : "本地TypeDef(无标记)";
}
// 枚举常量会被编译器内联为字面量，因此不会以 TypeDef 形式内嵌。
// 判定"是否为外部依赖"必须看 TypeRef：TypeDef 中没有、TypeRef 中也没有，
// 说明它是被内联的常量，不构成运行时依赖。
Dictionary<string, bool> inTypeRef = new();
foreach (TypeReferenceHandle h in md.TypeReferences)
{
    TypeReference tr = md.GetTypeReference(h);
    inTypeRef[md.GetString(tr.Name)] = true;
}

foreach (string t in targets)
{
    string verdict = found.ContainsKey(t)
        ? found[t]
        : (inTypeRef.ContainsKey(t)
            ? "外部 TypeRef → 运行时需要该程序集"
            : "既非 TypeDef 也非 TypeRef → 常量被内联，不构成运行时依赖");
    Console.WriteLine("  " + t.PadRight(24) + verdict);
}

Console.WriteLine();
int embedded = found.Values.Count(v => v.Contains("内嵌"));
Console.WriteLine(embedded > 0
    ? "结论: 类型已内嵌，运行时不需要 SolidWorks.Interop DLL。"
    : "结论: 未发现内嵌类型，运行时依赖外部 Interop 程序集。");
