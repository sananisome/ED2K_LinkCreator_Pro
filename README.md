# ED2K LinkCreator Pro

一个用于生成 eMule / aMule 兼容 ED2K 链接的 Electron 桌面工具。

## 下载

Windows x64 用户可在 [Releases](https://github.com/sananisome/ED2K_LinkCreator_Pro/releases) 中选择：

- `Setup.exe`：推荐，安装后启动最快
- `.zip`：解压即用，不写入安装信息

旧的单文件 portable 版每次启动都需要先解压 Electron 运行时，因此启动较慢，后续版本不再提供。

## 功能

- 拖入文件或文件夹，递归收集目录中的普通文件
- 通过系统选择器批量添加文件或目录
- 搜索、筛选和移除队列项目
- 显示计算进度、速度与预计剩余时间
- 支持停止任务、清空队列
- 支持小写或大写 Hash
- 提供 Standard ED2K、HTML、Markdown、BBCode 和 CSV 输出
- 一键复制结果或保存到文件
- 可选复刻 ED2KLinkCreator v1.5 的单块文件错误算法，仅用于兼容旧结果

## 安装与运行

需要 Node.js 和 npm。

```bash
git clone https://github.com/sananisome/ED2K_LinkCreator_Pro.git
cd ED2K_LinkCreator_Pro
npm ci
npm start
```

## 使用

1. 将文件或文件夹拖入左侧区域，或点击“添加文件”“添加文件夹”。
2. 按需选择 Hash 大小写和兼容模式。
3. 点击“开始生成链接”。
4. 任务完成后选择输出格式，然后复制或保存结果。

相同路径只会加入队列一次。文件夹会递归展开，但不会跟随目录中的符号链接。

## ED2K 算法

标准块大小为 `9,728,000` 字节（9,500 KiB）：

```text
空文件      → MD4(空内容)
单块文件    → 该块的 MD4
多块文件    → MD4(各块 MD4 摘要的拼接)
```

输出格式：

```text
ed2k://|file|<文件名>|<字节数>|<32位MD4>|/
```

“复刻 v1.5 Bug 模式”会对单块文件再次计算一次 MD4，因此结果不兼容标准 eMule / aMule。除非需要比对旧工具结果，否则不要开启。

## 项目结构

```text
.
├── main.js          Electron 主进程、窗口与 IPC
├── preload.js       受限的渲染进程桥接 API
├── src/
│   ├── index.html   应用界面
│   ├── renderer.js  队列、任务与界面状态
│   ├── styles.css   界面样式
│   ├── files.js     文件与目录收集
│   ├── ed2k.js      ED2K 分块与链接生成
│   └── md4.js       RFC 1320 MD4 实现
├── assets/
│   ├── app-icon.png 应用图标源文件
│   └── app-icon.ico Windows 多尺寸图标
└── test/
    └── app.test.js  文件收集、MD4 与 ED2K 测试
```

主进程负责文件系统访问和哈希任务；渲染进程只管理界面状态。拖拽文件的系统路径通过 preload 中的 Electron `webUtils` 获取，不直接向页面开放 Node.js。

## 测试

```bash
npm test
```

测试使用 Node.js 内置测试运行器，无额外测试依赖。

## 构建 Windows 发行包

```bash
npm run build
```

构建结果写入 `dist/`，包括 Windows x64 安装版和 ZIP 免安装版。
