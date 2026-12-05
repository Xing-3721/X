# Origin 2024 本地执行与授权

## 只读探测

默认安装根目录：`D:\Program Files\OriginLab\Origin2024`。

在 Windows PowerShell 中可先只读检查：

```powershell
$originRoot = 'D:\Program Files\OriginLab\Origin2024'
Get-ChildItem -Path $originRoot -Filter Origin64.exe -Recurse -ErrorAction SilentlyContinue
py -c "import originpro; print(originpro.__version__)"
```

只读探测不安装软件、不更改配置、不启动 Origin。路径中含空格，启动时必须使用带引号的完整路径或 PowerShell `Start-Process -FilePath`。

## 需要即时授权的动作

在执行下列动作前展示准确命令、输入路径、输出路径和是否覆盖，并取得用户明确授权：

- `Start-Process` 或其他方式启动 `Origin64.exe`；
- 用 Python 连接或启动 Origin，会打开/修改工程的 `originpro` 代码；
- 执行 LabTalk、GUI 自动化或宏；
- `pip install`、升级包或改变 Python 环境；
- 保存 `.opju`、导出 PDF/EPS/TIFF，或写入用户指定的 Windows 目录；
- 修改主题、模板、用户配置、注册表、PATH 或安全设置。

若用户只授权启动，不得据此覆盖文件、安装依赖或修改模板。若输出文件已存在，先请求覆盖授权或生成新版本文件名。

## 推荐执行顺序

1. 在当前工作区检查数据并生成脚本。
2. 在本机做只读探测，确认实际 `Origin64.exe` 路径和 `originpro` 状态。
3. 展示将执行的本机命令及输入/输出路径，取得授权。
4. 运行脚本并收集 Origin/Python 输出。
5. 核验 `.opju` 与导出图是否真实存在，再报告完成。

OriginPro 是首选，因为脚本可审计、可重复；LabTalk 用于 API 缺口；GUI 自动化易受窗口焦点和版本差异影响，只作最后手段。
