# 蓝译 · Lanyi Translator Pet

一只住在 Windows 桌面上的天蓝黑色小猫：拖动可移动，单击框选英文，随即在原文旁显示流式中文译文。支持剪贴板翻译、专注模式和固定大小滚动译文窗口。

![蓝译桌宠预览](docs/pet-preview.png)

## 功能特性

- **屏幕框选翻译**：单击小猫后框选英文区域，使用 Windows OCR 在本地识别文字。
- **流式译文**：通过 Kimi API 逐段生成并显示中文，减少等待完整响应的时间。
- **剪贴板翻译**：双击小猫，直接翻译剪贴板中的文字。
- **不遮挡原文**：译文显示在选区附近，窗口会自动限制在屏幕范围内。
- **长文滚动**：译文窗口固定为 390 × 420，剩余内容可通过滚轮或滚动条浏览。
- **专注模式**：右键切换小体积、半透明桌宠；翻译窗口始终保持不透明。
- **可拖动桌宠**：透明背景、动画状态、位置记忆，无黑色方框。
- **原文对照**：译文完成后可展开原文、复制译文或按 Esc 关闭。

## 运行环境

- Windows 10 或 Windows 11
- Python 3.10 或更高版本，需包含 Tkinter
- Windows 英文 OCR 识别器（建议安装英文语言包）
- 一个可用的 [Kimi API Key](https://platform.moonshot.cn/console/api-keys)

> OCR 在本机完成；框选或剪贴板中的待翻译文字会发送至 Moonshot AI 接口。使用 API 会产生相应费用，请以开放平台当前价格为准。

## 快速开始

### 方式一：自动安装

1. 安装 Python，并在安装时启用 Python Launcher。
2. 双击 `install.bat`，脚本会创建 `.venv` 并安装依赖。
3. 安装完成后，蓝译会自动启动。

### 方式二：手动安装

```bat
git clone https://github.com/Leeyuxuan2008/lanyi-translator-pet.git
cd lanyi-translator-pet
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

双击 `helper/启动蓝译助手.vbs`，或运行：

```bat
.venv\Scripts\python.exe helper\translator_helper.py
```

首次使用时，**中键单击小猫**打开设置，填入 Kimi API Key。默认模型为 `kimi-k3`，接口地址为 `https://api.moonshot.cn/v1/chat/completions`。

## 操作方式

| 操作 | 功能 |
| --- | --- |
| 拖动小猫 | 移动桌宠并保存位置 |
| 单击小猫 | 打开屏幕框选层，拖动选择英文区域 |
| 双击小猫 | 翻译剪贴板中的文字 |
| 右键小猫 | 开启或退出专注模式 |
| 中键小猫 | 打开 API 与模型设置 |
| 鼠标滚轮 | 浏览超出可视区域的译文 |
| 拖动译文标题栏 | 移动译文窗口 |
| Esc | 取消框选或关闭译文窗口 |

## 配置与隐私

配置保存在本机 `helper/helper-config.json`，包括 API Key、模型、桌宠位置与专注模式状态。该文件已被 `.gitignore` 排除，不会随项目提交。

请勿截图公开或上传自己的 `helper/helper-config.json`、API Key 及其他个人配置。若密钥意外泄露，请立即在 Kimi 开放平台轮换。

## 项目结构

```text
lanyi-translator-pet/
├── helper/
│   ├── translator_helper.py    # OCR、流式翻译、译文窗口与应用状态
│   ├── desktop_pet.py          # 透明桌宠、动画、拖动与鼠标交互
│   ├── ocr.ps1                 # Windows OCR 调用
│   ├── 启动蓝译助手.vbs         # 无控制台窗口启动
│   └── test_*.py               # 离线测试与桌面交互测试
├── pets/lanyi/
│   ├── pet.json                # 桌宠动画清单
│   └── spritesheet.png         # 原创桌宠动画图集
├── docs/pet-preview.png
├── install.bat
└── requirements.txt
```

`pets/lanyi` 同时保留标准桌宠包结构，便于在支持该清单格式的主程序中复用。

## 开发验证

安装依赖后，可运行：

```bat
py -3 helper/test_translation_stream.py
py -3 helper/test_helper_integration.py
py -3 helper/test_popup_scroll.py
py -3 helper/test_native_pet.py
```

测试不需要真实 API Key；其中桌面交互测试会短暂打开并关闭窗口。

## 开源许可

代码与桌宠素材采用 [MIT License](LICENSE)，欢迎提交 Issue 或 Pull Request。
