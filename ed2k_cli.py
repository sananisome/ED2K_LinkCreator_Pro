#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ed2k_cli.py —— ed2k 链接生成命令行工具
=====================================
用法:
    python ed2k_cli.py <文件> [<文件> ...]
    python ed2k_cli.py <文件> --upper      # 输出大写哈希（复刻原工具风格）
    python ed2k_cli.py <文件> --buggy      # 复刻原工具的 Bug 算法输出，用于对比
    python ed2k_cli.py <文件> --both       # 同时输出正确版与 Bug 版，便于对比

示例:
    python ed2k_cli.py movie.avi
    python ed2k_cli.py a.bin b.bin --upper

特性:
    - 支持批量文件
    - 实时进度（百分比）显示到 stderr，不污染 stdout 的链接输出
    - 哈希默认小写（eMule 规范）；--upper 切换大写
    - 大文件流式分块读取，内存占用恒定（≈9.7MB/块 × 线程数）
"""
import sys
import os
import argparse

from ed2k_hash import ed2k_link, ed2k_link_buggy


def fmt_size(n):
    """人类可读的字节数。"""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.2f} {unit}" if unit != "B" else f"{n} {unit}"
        n /= 1024
    return f"{n:.2f} TB"


def make_progress_cb(label, total):
    """构造一个写向 stderr 的进度回调。"""
    last_pct = [-1]

    def cb(done, total_bytes):
        if total_bytes <= 0:
            return
        pct = int(done * 100 / total_bytes)
        if pct != last_pct[0] and pct % 5 == 0:
            last_pct[0] = pct
            sys.stderr.write(f"\r  [{label}] {pct:3d}%  ")
            sys.stderr.flush()

    return cb


def main(argv):
    parser = argparse.ArgumentParser(
        description="生成 ed2k:// 文件链接（修复版，兼容 eMule/aMule）",
        prog="ed2k_cli.py",
    )
    parser.add_argument("files", nargs="+", help="待计算的一个或多个文件")
    parser.add_argument("--upper", action="store_true",
                        help="哈希使用大写十六进制（默认小写，符合 eMule 规范）")
    parser.add_argument("--buggy", action="store_true",
                        help="复刻原工具 ED2KLinkCreatorv1.5 的 Bug 算法输出（仅用于对比）")
    parser.add_argument("--both", action="store_true",
                        help="同时输出正确版与 Bug 版，便于对比")
    args = parser.parse_args(argv)

    if args.both and args.buggy:
        parser.error("--buggy 与 --both 互斥")

    exit_code = 0
    for path in args.files:
        if not os.path.isfile(path):
            sys.stderr.write(f"[!] 文件不存在或不是普通文件：{path}\n")
            exit_code = 1
            continue
        size = os.path.getsize(path)
        label = os.path.basename(path)
        if len(label) > 30:
            label = label[:27] + "..."
        sys.stderr.write(f"[*] {path}  ({fmt_size(size)})\n")

        if args.both:
            # 对比模式：同时显示正确版与 Bug 版
            cb = make_progress_cb(label, size)
            correct = ed2k_link(path, progress_cb=cb, upper=False)
            cb2 = make_progress_cb(label, size)
            buggy = ed2k_link_buggy(path, progress_cb=cb2)
            sys.stderr.write("\n")
            print(f"正确版(eMule兼容): {correct}")
            print(f"原工具Bug版     : {buggy}")
            same = correct.split("|")[-2].lower() == buggy.split("|")[-2].lower()
            print(f"两者哈希{'相同' if same else '不同（单块文件下会不同 → 即原工具 Bug）'}")
        elif args.buggy:
            cb = make_progress_cb(label, size)
            link = ed2k_link_buggy(path, progress_cb=cb)
            sys.stderr.write("\n")
            print(link)
        else:
            cb = make_progress_cb(label, size)
            link = ed2k_link(path, progress_cb=cb, upper=args.upper)
            sys.stderr.write("\n")
            print(link)
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
