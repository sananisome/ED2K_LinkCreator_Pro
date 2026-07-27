# ed2k 重实现（修复版）

本目录是 `ED2KLinkCreatorv1.5.exe` 中 ed2k 哈希算法的**正确重实现**，修复了原工具对单块文件多做一次 MD4 的 Bug。

## 文件清单

| 文件 | 说明 |
|---|---|
| `md4.py` | 纯 Python MD4（RFC 1320）。当系统 OpenSSL 不支持 MD4（3.x 默认禁用 legacy provider）时作为回退。自带 RFC 1320 测试向量自检。 |
| `ed2k_hash.py` | 核心算法模块。提供 `ed2k_hash`/`ed2k_hash_hex`/`ed2k_link`（正确版）与 `ed2k_hash_buggy`/`ed2k_link_buggy`（复刻原工具 Bug 版，仅用于对比）。 |
| `ed2k_cli.py` | 命令行入口，支持批量、进度、大小写切换、Bug 版对比。 |
| `ed2k_gui.py` | 图形界面（CustomTkinter）。文件/文件夹添加、拖拽队列、单项移除、后台线程计算、停止任务、复制/保存链接、大小写切换。 |

## 快速使用

```bash
# 生成单个文件的 ed2k 链接（小写哈希，eMule 规范）
python ed2k_cli.py movie.avi

# 批量
python ed2k_cli.py a.bin b.bin c.iso

# 大写哈希（复刻原工具风格）
python ed2k_cli.py movie.avi --upper

# 同时显示正确版与原工具 Bug 版，用于对比
python ed2k_cli.py smallfile.txt --both
```

进度信息写入 stderr，链接写入 stdout，可安全管道重定向：
```bash
python ed2k_cli.py *.mkv > links.txt 2>progress.log
```

## 作为库使用

```python
from ed2k_hash import ed2k_link, ed2k_hash_hex

# 直接生成链接
print(ed2k_link("path/to/file.iso"))

# 只取哈希（小写）
print(ed2k_hash_hex("path/to/file.iso"))

# 带进度回调
def cb(done, total):
    print(f"\r{done}/{total}", end="")
ed2k_link("bigfile.iso", progress_cb=cb)
```

## 图形界面（ed2k_gui.py）

基于 CustomTkinter 的现代化 GUI，功能对标原工具并修复算法。

```bash
python ed2k_gui.py
```

功能：

- **文件/文件夹添加**：点击「添加文件」或「添加文件夹」，文件夹会递归收集普通文件。
- **拖拽队列**：直接将文件或文件夹拖入窗口，支持批量与含空格路径，并可移除单个队列项。
- **后台线程计算**：哈希计算在独立线程进行，UI 不卡顿，并支持中途停止。
- **进度显示**：按总字节推进整体进度，队列逐项显示「等待 / 生成中 / 完成 / 错误 / 已停止」。
- **复制/保存链接**：一键复制全部链接到剪贴板，或保存为 txt 文件。
- **大小写切换**：默认小写（eMule 规范），可切换大写复刻原工具风格。
- **清空**：重置文件队列、进度与结果。

依赖：

```bash
pip install customtkinter tkinterdnd2
```

> `tkinterdnd2` 提供文件拖拽能力（CustomTkinter 本身基于 tkinter，不自带拖拽）。若未安装，GUI 仍可用，仅拖拽功能降级为提示用户用按钮选择。

## 算法（修复版，eMule/aMule 兼容）

```
PARTSIZE = 9,728,000 字节（9,500 KiB）

if 文件为空:        file_hash = MD4(b"")
elif 只有一块:      file_hash = 该块的 MD4        ← 修复点：不再二次 MD4
else (多块):        file_hash = MD4( 各块MD4摘要的拼接 )

链接: ed2k://|file|<名称>|<字节大小>|<32hex哈希>|/
```

## Bug 说明（原工具的缺陷）

原工具 `ED2KLinkCreatorv1.5.exe` 对**所有文件**都执行 `MD4(各块MD4拼接)`，即使文件只有一块也再做一次 MD4，导致单块文件（≤9.5MB）的哈希为 `MD4(MD4(整文件))` 而非 `MD4(整文件)`，与 eMule/aMule 客户端不兼容。

- **多块文件**（>9.5MB）：原工具输出正确，与 eMule 兼容。
- **单块文件**（≤9.5MB）：原工具输出错误，eMule 无法识别。

本重实现默认输出正确版；用 `--buggy` 或 `--both` 可复刻原工具输出做对比。

## 测试验证

### MD4 正确性（RFC 1320 向量）

```
$ python md4.py
OK   md4(b'')      = 31d6cfe0d16ae931b73c59d7e0c089c0
OK   md4(b'a')     = bde52cb31de33e46245e05fbdbd6fb24
OK   md4(b'abc')   = a448017aaf21d8525fc10ae87aa6729d
OK   md4(b'message digest') = d9130a8164549fe818874806e1c7014b
OK   md4(b'abcdefghijklmnopqrstuvwxyz') = d79e1c308aa5bbcdeea8ed63df412da9
OK   md4(b'ABC...XYZabc...xyz0123456789') = 043f8582f241db351ce627e153e7f0e4
OK   md4(b'1234567890'*8) = e33b4ddc9c38f2199c3e7b164fcc0536
OK   md4(b'a'*1000000)    = bbce80cc6bb65e5c6745e30d4eeca9a4
ALL PASS
```

（本纯 Python 实现已与系统 hashlib 的 MD4 在所有向量上逐字节一致。）

### 单块文件 Bug 实证

```
单块文件（5,000 字节）：
  正确版 ed2k_hash       : 41d5d24af24b05057eaa562bdbb6c610   == MD4(整文件)      ✓
  Bug版  ed2k_hash_buggy : 585bda00966a97a63a60b6907657236c   == MD4(MD4(整文件))  ✗
  整文件 MD4 (参考)      : 41d5d24af24b05057eaa562bdbb6c610

恰好1块文件（9,728,000 字节）：
  正确版: 240568858a65f85133d858f538d17467  == 块MD4      ✓
  Bug版 : fd16aed7901dd67f598d98c741ec254c  != 块MD4      ✗

多块文件（9,728,015 字节，2块）：
  正确版: 55d2ae5947da5a38cecbafc601e1cb97
  Bug版 : 55d2ae5947da5a38cecbafc601e1cb97   （两版相同）
```

## 依赖

**核心算法（`md4.py` / `ed2k_hash.py` / `ed2k_cli.py`）：**
- Python 3.7+
- 标准库 `hashlib`、`struct`、`argparse`、`pathlib`、`os`、`concurrent.futures`
- **无第三方依赖**。若系统 OpenSSL 支持 MD4（多数 Linux/macOS、旧版 Windows Python）则直接用 hashlib；否则自动回退到本目录的 `md4.py`。

**图形界面（`ed2k_gui.py`）：**
- 额外需要 `customtkinter`（UI 框架）和 `tkinterdnd2`（文件拖拽）
- 安装：`pip install customtkinter tkinterdnd2`
- 拖拽功能在 `tkinterdnd2` 缺失时自动降级，不影响按钮选择文件。
