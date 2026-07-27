# -*- coding: utf-8 -*-
"""
md4.py —— 纯 Python MD4 实现（RFC 1320）
=====================================
用途：eDonkey/ed2k 哈希依赖 MD4。当系统 OpenSSL（3.x 默认将 MD4 移入
legacy provider 且常被禁用，导致 `hashlib.new('md4')` 抛
ValueError）时，本模块作为回退实现提供 MD4。

实现严格遵循 RFC 1320，已用 RFC 测试向量校验：
    MD4("")       = 31d6cfe0d16ae931b73c59d7e0c089c0
    MD4("a")      = bde52cb31de33e46245e05fbdbd6fb24
    MD4("abc")    = a448017aaf21d8525fc10ae87aa6729d
    MD4("message digest") = d9130a8164549fe818874806e1c7014b
    MD4(26个"a-z"字母)     = d79e1c308aa5bbcdeea8ed63df412da9
"""

import struct

# 32位掩码
_MASK = 0xFFFFFFFF

# 初始链接变量（RFC 1320 第3步）
_IV = (0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476)

# 每轮常量
_C1 = 0x5A827999   # 第2轮 = floor(2**30 * sqrt(2))
_C2 = 0x6ED9EBA1   # 第3轮 = floor(2**30 * sqrt(3))


def _rotl(x: int, s: int) -> int:
    """32位循环左移。"""
    x &= _MASK
    return ((x << s) | (x >> (32 - s))) & _MASK


def _F(x, y, z):
    """第1轮函数：(x AND y) OR (NOT x AND z)。"""
    return (x & y) | (~x & z)

def _G(x, y, z):
    """第2轮函数：(x AND y) OR (x AND z) OR (y AND z)。"""
    return (x & y) | (x & z) | (y & z)

def _H(x, y, z):
    """第3轮函数：x XOR y XOR z。"""
    return x ^ y ^ z


def _compress(state, X):
    """对单个512位（64字节）分组 X（16个32位小端字）执行压缩。

    state: (A, B, C, D) 链接变量；返回压缩后的新链接变量。
    """
    a, b, c, d = state

    # ---- 第1轮：F，无常量，移位 [3,7,11,19]，字序 0..15 ----
    a = _rotl((a + _F(b, c, d) + X[0])  & _MASK, 3)
    d = _rotl((d + _F(a, b, c) + X[1])  & _MASK, 7)
    c = _rotl((c + _F(d, a, b) + X[2])  & _MASK, 11)
    b = _rotl((b + _F(c, d, a) + X[3])  & _MASK, 19)
    a = _rotl((a + _F(b, c, d) + X[4])  & _MASK, 3)
    d = _rotl((d + _F(a, b, c) + X[5])  & _MASK, 7)
    c = _rotl((c + _F(d, a, b) + X[6])  & _MASK, 11)
    b = _rotl((b + _F(c, d, a) + X[7])  & _MASK, 19)
    a = _rotl((a + _F(b, c, d) + X[8])  & _MASK, 3)
    d = _rotl((d + _F(a, b, c) + X[9])  & _MASK, 7)
    c = _rotl((c + _F(d, a, b) + X[10]) & _MASK, 11)
    b = _rotl((b + _F(c, d, a) + X[11]) & _MASK, 19)
    a = _rotl((a + _F(b, c, d) + X[12]) & _MASK, 3)
    d = _rotl((d + _F(a, b, c) + X[13]) & _MASK, 7)
    c = _rotl((c + _F(d, a, b) + X[14]) & _MASK, 11)
    b = _rotl((b + _F(c, d, a) + X[15]) & _MASK, 19)

    # ---- 第2轮：G，常量 _C1，移位 [3,5,9,13]，字序 0,4,8,12,1,5,...,3,7,11,15 ----
    a = _rotl((a + _G(b, c, d) + X[0]  + _C1) & _MASK, 3)
    d = _rotl((d + _G(a, b, c) + X[4]  + _C1) & _MASK, 5)
    c = _rotl((c + _G(d, a, b) + X[8]  + _C1) & _MASK, 9)
    b = _rotl((b + _G(c, d, a) + X[12] + _C1) & _MASK, 13)
    a = _rotl((a + _G(b, c, d) + X[1]  + _C1) & _MASK, 3)
    d = _rotl((d + _G(a, b, c) + X[5]  + _C1) & _MASK, 5)
    c = _rotl((c + _G(d, a, b) + X[9]  + _C1) & _MASK, 9)
    b = _rotl((b + _G(c, d, a) + X[13] + _C1) & _MASK, 13)
    a = _rotl((a + _G(b, c, d) + X[2]  + _C1) & _MASK, 3)
    d = _rotl((d + _G(a, b, c) + X[6]  + _C1) & _MASK, 5)
    c = _rotl((c + _G(d, a, b) + X[10] + _C1) & _MASK, 9)
    b = _rotl((b + _G(c, d, a) + X[14] + _C1) & _MASK, 13)
    a = _rotl((a + _G(b, c, d) + X[3]  + _C1) & _MASK, 3)
    d = _rotl((d + _G(a, b, c) + X[7]  + _C1) & _MASK, 5)
    c = _rotl((c + _G(d, a, b) + X[11] + _C1) & _MASK, 9)
    b = _rotl((b + _G(c, d, a) + X[15] + _C1) & _MASK, 13)

    # ---- 第3轮：H，常量 _C2，移位 [3,9,11,15]，字序 0,8,4,12,2,10,6,14,1,9,5,13,3,11,7,15 ----
    a = _rotl((a + _H(b, c, d) + X[0]  + _C2) & _MASK, 3)
    d = _rotl((d + _H(a, b, c) + X[8]  + _C2) & _MASK, 9)
    c = _rotl((c + _H(d, a, b) + X[4]  + _C2) & _MASK, 11)
    b = _rotl((b + _H(c, d, a) + X[12] + _C2) & _MASK, 15)
    a = _rotl((a + _H(b, c, d) + X[2]  + _C2) & _MASK, 3)
    d = _rotl((d + _H(a, b, c) + X[10] + _C2) & _MASK, 9)
    c = _rotl((c + _H(d, a, b) + X[6]  + _C2) & _MASK, 11)
    b = _rotl((b + _H(c, d, a) + X[14] + _C2) & _MASK, 15)
    a = _rotl((a + _H(b, c, d) + X[1]  + _C2) & _MASK, 3)
    d = _rotl((d + _H(a, b, c) + X[9]  + _C2) & _MASK, 9)
    c = _rotl((c + _H(d, a, b) + X[5]  + _C2) & _MASK, 11)
    b = _rotl((b + _H(c, d, a) + X[13] + _C2) & _MASK, 15)
    a = _rotl((a + _H(b, c, d) + X[3]  + _C2) & _MASK, 3)
    d = _rotl((d + _H(a, b, c) + X[11] + _C2) & _MASK, 9)
    c = _rotl((c + _H(d, a, b) + X[7]  + _C2) & _MASK, 11)
    b = _rotl((b + _H(c, d, a) + X[15] + _C2) & _MASK, 15)

    # 加上压缩前的状态
    return ((a + state[0]) & _MASK,
            (b + state[1]) & _MASK,
            (c + state[2]) & _MASK,
            (d + state[3]) & _MASK)


class MD4:
    """增量式 MD4 哈希，接口模仿 hashlib 的用法。"""

    block_size = 64
    digest_size = 16

    def __init__(self, data: bytes = b""):
        self._state = _IV
        self._buf = bytearray()
        self._length = 0  # 已处理字节数
        if data:
            self.update(data)

    def update(self, data: bytes) -> None:
        if isinstance(data, str):
            data = data.encode("utf-8")
        self._length += len(data)
        self._buf.extend(data)
        # 每凑满一个64字节分组就压缩一次
        while len(self._buf) >= 64:
            block = bytes(self._buf[:64])
            X = struct.unpack("<16I", block)
            self._state = _compress(self._state, X)
            del self._buf[:64]

    def digest(self) -> bytes:
        # 复制状态，避免破坏增量更新
        state = self._state
        buf = bytearray(self._buf)
        length = self._length

        # 填充：追加 0x80，再追加 0x00 直到长度 ≡ 56 (mod 64)，
        # 最后追加原始消息位长（小端 64 位）。
        bitlen = (length * 8) & 0xFFFFFFFFFFFFFFFF
        buf.append(0x80)
        while len(buf) % 64 != 56:
            buf.append(0x00)
        buf.extend(struct.pack("<Q", bitlen))

        # 处理填充后的所有完整分组
        for i in range(0, len(buf), 64):
            X = struct.unpack("<16I", bytes(buf[i:i + 64]))
            state = _compress(state, X)

        return struct.pack("<4I", *state)

    def hexdigest(self) -> str:
        return self.digest().hex()


def md4(data: bytes) -> bytes:
    """一次性计算 MD4，返回 16 字节摘要。"""
    return MD4(data).digest()


def md4hex(data: bytes) -> str:
    """一次性计算 MD4，返回 32 字符小写十六进制摘要。"""
    return MD4(data).hexdigest()


if __name__ == "__main__":
    # RFC 1320 测试向量自检
    cases = [
        (b"",                "31d6cfe0d16ae931b73c59d7e0c089c0"),
        (b"a",               "bde52cb31de33e46245e05fbdbd6fb24"),
        (b"abc",             "a448017aaf21d8525fc10ae87aa6729d"),
        (b"message digest",  "d9130a8164549fe818874806e1c7014b"),
        (b"abcdefghijklmnopqrstuvwxyz",
                              "d79e1c308aa5bbcdeea8ed63df412da9"),
        (b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
                              "043f8582f241db351ce627e153e7f0e4"),
        (b"1234567890" * 8,  "e33b4ddc9c38f2199c3e7b164fcc0536"),
        # 100万个 'a'（RFC 1320 附录 A 最后一条向量）
        (b"a" * 1000000,     "bbce80cc6bb65e5c6745e30d4eeca9a4"),
    ]
    ok = True
    for data, expect in cases:
        got = md4hex(data)
        status = "OK " if got == expect else "FAIL"
        if got != expect:
            ok = False
        print("%s  md4(%r) = %s  (期望 %s)" % (status, data[:40], got, expect))
    print("ALL PASS" if ok else "SOME FAILED")
