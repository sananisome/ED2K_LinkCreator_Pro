# -*- coding: utf-8 -*-
"""
ed2k_hash.py —— eDonkey/ed2k 文件哈希与链接生成（修复版）
=========================================================
本模块是 ED2KLinkCreatorv1.5.exe 中 subthread.Get_ED2K 算法的
**正确重实现**，修复了原工具的一个算法 Bug（见下文）。

【原工具的 Bug】
原工具对 *所有* 文件都执行：file_hash = MD4( 各块MD4的拼接 )。
但对于单块文件（文件大小 ≤ 9,728,000 字节），eDonkey/eMule/aMule
规范要求 file_hash 直接等于该块本身的 MD4（即对整文件求一次 MD4），
而 *不是* MD4(MD4(整文件))。因此原工具对单块文件生成的 ed2k 链接与
eMule/aMule 客户端不兼容。

【本实现】遵循 eMule/aMule/aLinkCreator 的标准算法：
  1. 文件按 9,728,000 字节（9,500 KiB）分块；
  2. 对每一块求 MD4（16 字节摘要）；
  3. 若文件为空           → file_hash = MD4(b"")；
     若只有一块           → file_hash = 该块的 MD4（修复点：不再二次 MD4）；
     若有多块             → file_hash = MD4( 各块MD4摘要的拼接 )；
  4. 链接格式：ed2k://|file|<名称>|<字节大小>|<32位hex哈希>|/
     哈希使用小写十六进制（符合 aLinkCreator/eMule 规范）。

参考实现：
  - aMule aLinkCreator: src/utils/aLinkCreator/src/ed2khash.cpp
  - eMule:              src/KnownFile.cpp (CreateHashFromInput)
  - takeiteasy/ed2k:    ed2k.c (too_small 单块处理)
"""

import os
from pathlib import Path

# eDonkey 标准“块”（part）大小：9,500 KiB = 9,728,000 字节
PARTSIZE = 9728000

# MD4 摘要长度（字节）
MD4_DIGEST_SIZE = 16


def _detect_md4_backend():
    """检测可用的 MD4 后端：优先 C 实现（hashlib），回退纯 Python。

    Python 3.9+ 支持 usedforsecurity=False 参数，即使 OpenSSL 3.x
    禁用了 legacy provider 中的 MD4，也能成功调用 C 实现。
    ed2k 哈希不用于安全场景，此参数合理正当。
    """
    try:
        import hashlib
        hashlib.new("md4", usedforsecurity=False)
        return "hashlib"
    except (ValueError, TypeError):
        return "pure"


_MD4_BACKEND = _detect_md4_backend()


def _make_md4():
    """创建增量式 MD4 哈希对象（支持 .update() / .digest()）。"""
    if _MD4_BACKEND == "hashlib":
        import hashlib
        return hashlib.new("md4", usedforsecurity=False)
    from md4 import MD4
    return MD4()


def _md4(data: bytes) -> bytes:
    """一次性 MD4 哈希，返回 16 字节摘要。"""
    h = _make_md4()
    h.update(data)
    return h.digest()


# 内部读取粒度：64 KB（平衡进度精度与系统调用开销）
_READ_CHUNK = 65536


def ed2k_block_hashes(path, progress_cb=None):
    """读取文件并返回 (file_size, [每块的16字节MD4摘要])。

    使用增量式 MD4 + 64KB 读取粒度，避免纯 Python 回退时长时间阻塞。
    progress_cb(done_bytes, total_bytes) 可选，用于进度上报。
    """
    file_size = os.path.getsize(path)
    hashes = []
    bytes_read = 0
    with open(path, "rb") as f:
        while True:
            hasher = _make_md4()
            block_bytes = 0
            while block_bytes < PARTSIZE:
                to_read = min(_READ_CHUNK, PARTSIZE - block_bytes)
                data = f.read(to_read)
                if not data:
                    break
                hasher.update(data)
                block_bytes += len(data)
                bytes_read += len(data)
                if progress_cb is not None:
                    progress_cb(bytes_read, file_size)
            if block_bytes == 0:
                break
            hashes.append(hasher.digest())
    return file_size, hashes


def ed2k_hash(path, progress_cb=None):
    """计算文件的 eDonkey 文件哈希，返回 16 字节摘要。

    算法（修复版）：
        空文件     → MD4(b"")
        单块文件   → 该块 MD4（即整文件的 MD4）
        多块文件   → MD4( 各块MD4摘要的拼接 )
    """
    file_size, block_hashes = ed2k_block_hashes(path, progress_cb)
    if file_size == 0:
        return _md4(b"")
    if len(block_hashes) == 1:
        # 修复点：单块文件直接用该块的 MD4，不再二次 MD4
        return block_hashes[0]
    return _md4(b"".join(block_hashes))


def ed2k_hash_hex(path, progress_cb=None, upper=False):
    """计算 ed2k 文件哈希，返回 32 字符十六进制字符串。

    upper=False（默认）：小写（eMule/aLinkCreator 规范）。
    upper=True：大写（复刻原工具 ED2KLinkCreatorv1.5 的风格，用于对比）。
    """
    h = ed2k_hash(path, progress_cb).hex()
    return h.upper() if upper else h


def ed2k_link(path, progress_cb=None, upper=False):
    """生成 ed2k:// 文件链接字符串。

    返回形如：ed2k://|file|<名称>|<字节大小>|<32hex哈希>|/
    """
    name = os.path.basename(path)
    size = os.path.getsize(path)
    h = ed2k_hash_hex(path, progress_cb=progress_cb, upper=upper)
    return f"ed2k://|file|{name}|{size}|{h}|/"


# ---------------------------------------------------------------------------
# 兼容：复刻原工具 ED2KLinkCreatorv1.5 的『有 Bug 的』算法，仅用于对比验证
# ---------------------------------------------------------------------------

def ed2k_hash_buggy(path, progress_cb=None):
    """复刻原工具的（错误）算法：始终对所有文件执行 MD4(各块MD4拼接)。

    即便文件只有一块，也会再做一次 MD4，得到 MD4(MD4(整文件))。
    本函数仅用于与原工具的输出做对比，演示 Bug；请勿用于实际生成链接。
    """
    file_size, block_hashes = ed2k_block_hashes(path, progress_cb)
    return _md4(b"".join(block_hashes))


def ed2k_link_buggy(path, progress_cb=None):
    """复刻原工具的链接输出（大写哈希 + Bug 算法），仅用于对比。"""
    name = os.path.basename(path)
    size = os.path.getsize(path)
    h = ed2k_hash_buggy(path, progress_cb).hex().upper()
    return f"ed2k://|file|{name}|{size}|{h}|/"
