# tools/ · 构建与部署脚本

| 文件 | 用途 |
| --- | --- |
| `register.bat` | 注册插件 DLL（需管理员权限） |
| `unregister.bat` | 卸载注册 |
| `build.bat` | 待建：一键编译 Release x64 |
| `pack.iss` | 待建：Inno Setup 打包脚本，生成安装包 |
| `sign.snk` | 待建：强名称密钥（生产环境必需） |

## 注意事项

- 注册必须使用 `Framework64` 目录下的 `RegAsm.exe`，用 32 位那个会失败
- 生产环境必须强名称签名，否则 `/codebase` 注册会告警，且可能与其它程序集冲突
- 脚本内容保持纯 ASCII，避免中文路径与编码问题
- 打包前确认：目标机器 SW 版本、.NET Framework 4.8 是否已装、是否需要管理员权限写入 HKLM
