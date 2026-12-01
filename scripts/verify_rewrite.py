#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""改写保真校验：确认"只改了文风，没改技术"。

用法:
    python scripts/verify_rewrite.py --before draft.md --after out.md
    python scripts/verify_rewrite.py --before d1.md d2.md --after o1.md o2.md   # 按顺序配对
    python scripts/verify_rewrite.py --before draft.md --after out.md --quiet

检查项（全部为硬性）:
    1. 代码块内容是否原样保留（按多重集比较，允许正文里重新排序）
    2. 行内代码是否保留
    3. 标识符（函数名/变量名/类名/文件名等拉丁 token）是否丢失
    4. 数字与版本号是否丢失
    5. URL 是否保留

退出码: 0 = PASS，1 = FAIL，2 = 用法错误
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

FENCE_RE = re.compile(r"```([^\n`]*)\n(.*?)```", re.S)
INLINE_CODE_RE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
URL_RE = re.compile(r"https?://[^\s)>\]]+")
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_\-\.]{2,}")
NUM_RE = re.compile(r"\d+(?:\.\d+)+|\d+")

# 英文常用词不算技术标识符，避免把 the / and 当漏项
STOP_EN = set("""
the and for with that this from your you are was were will can not but all any how why
what when where which who use used using into out off over under than then there their
http https www com org net io api app src lib doc docs code test tests readme md txt
""".split())

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?])|\n+")


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n")


def norm_block(body: str) -> str:
    lines = [ln.rstrip() for ln in body.strip("\n").splitlines()]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def collect(text: str) -> dict:
    fences = Counter(norm_block(b) for _, b in FENCE_RE.findall(text))
    inline = Counter(s.strip() for s in INLINE_CODE_RE.findall(text))
    urls = Counter(u.rstrip(".,;") for u in URL_RE.findall(text))
    idents = Counter(t for t in IDENT_RE.findall(text)
                     if t.lower() not in STOP_EN and not t.isdigit())
    nums = Counter(NUM_RE.findall(text))
    return {"fence": fences, "inline": inline, "url": urls, "ident": idents, "num": nums}


def prose_stats(text: str) -> dict:
    prose = FENCE_RE.sub("\n\n", text)
    prose = INLINE_CODE_RE.sub("", prose)
    prose = re.sub(r"^#{1,6}\s+", "", prose, flags=re.M)
    paras = [p.strip() for p in re.split(r"\n\s*\n", prose) if p.strip()]
    sents: list[int] = []
    single = 0
    for p in paras:
        ss = [s.strip() for s in SENT_SPLIT_RE.split(p) if len(s.strip()) >= 2]
        if len(ss) == 1:
            single += 1
        sents.extend(len(re.sub(r"\s+", "", s)) for s in ss)
    return {
        "chars": len(CJK_RE.findall(prose)),
        "paras": len(paras),
        "sents": len(sents),
        "avg_sent": (sum(sents) / len(sents)) if sents else 0.0,
        "single_ratio": (single / len(paras)) if paras else 0.0,
    }


def diff_multi(before: Counter, after: Counter) -> list[str]:
    """多重集比较：每个要素的出现次数都不能少（代码块/行内代码/URL）。"""
    lost = []
    for k, v in before.items():
        have = after.get(k, 0)
        if have < v:
            lost.append(k if have == 0 else f"{k}（需 {v} 处，实际 {have}）")
    return lost


def diff_presence(before: Counter, after: Counter) -> list[str]:
    """存在性比较：只要还在就不算丢（标识符/数字在正文里重复次数本来就会变）。"""
    return [k for k in before if after.get(k, 0) == 0]


def check_pair(before_path: Path, after_path: Path, quiet: bool) -> bool:
    b_txt, a_txt = read(before_path), read(after_path)
    b, a = collect(b_txt), collect(a_txt)

    rows = []
    drops: list[str] = []
    specs = [("代码块", "fence", "multi"), ("行内代码", "inline", "multi"),
             ("URL", "url", "multi"), ("标识符", "ident", "presence"),
             ("数字/版本", "num", "presence")]
    for label, key, mode in specs:
        lost = diff_multi(b[key], a[key]) if mode == "multi" else diff_presence(b[key], a[key])
        if mode == "presence":
            for k, v in b[key].items():
                have = a[key].get(k, 0)
                if 0 < have < v:
                    drops.append(f"{label}：{k} {v} → {have}")
        passed = not lost
        rows.append((label, sum(b[key].values()), sum(a[key].values()), len(lost), passed, lost))

    sb, sa = prose_stats(b_txt), prose_stats(a_txt)

    if not quiet:
        print("=" * 66)
        print(f"改写前: {before_path}")
        print(f"改写后: {after_path}")
        print("-" * 66)
        print(f"{'要素':<10}{'原文':>8}{'成稿':>8}{'丢失':>8}   结果")
        for label, nb, na, n, passed, _ in rows:
            print(f"{label:<10}{nb:>8}{na:>8}{n:>8}   {'PASS' if passed else 'FAIL'}")
        print("-" * 66)
        print(f"{'指标':<10}{'原文':>8}{'成稿':>8}   变化")
        print(f"{'字数':<10}{sb['chars']:>8}{sa['chars']:>8}   {sa['chars'] - sb['chars']:+d}")
        print(f"{'段落':<10}{sb['paras']:>8}{sa['paras']:>8}   {sa['paras'] - sb['paras']:+d}")
        print(f"{'平均句长':<10}{sb['avg_sent']:>8.1f}{sa['avg_sent']:>8.1f}   {sa['avg_sent'] - sb['avg_sent']:+.1f}")
        print(f"{'单句成段':<10}{sb['single_ratio'] * 100:>7.0f}%{sa['single_ratio'] * 100:>7.0f}%   "
              f"{(sa['single_ratio'] - sb['single_ratio']) * 100:+.0f}pt")

    lost_any = False
    for label, _, _, _, passed, lost in rows:
        if not passed:
            lost_any = True
            print(f"\n[缺失·{label}] 共 {len(lost)} 项：")
            for x in lost[:20]:
                print("  - " + x.replace("\n", " ⏎ ")[:120])
            if len(lost) > 20:
                print(f"  … 另有 {len(lost) - 20} 项")

    if not quiet and drops:
        print(f"\n[提示·计数减少] 共 {len(drops)} 项（不算失败，确认不是漏掉技术细节）：")
        for x in drops[:8]:
            print("  - " + x)

    if not quiet:
        print("-" * 66)
        if lost_any:
            print("结论: FAIL —— 有技术要素在改写中丢失或被改动，请还原后重跑。")
        else:
            if sa["chars"] < sb["chars"] * 0.55:
                print(f"结论: PASS（提示：字数减少 {(1 - sa['chars'] / sb['chars']) * 100:.0f}%，"
                      f"确认删掉的是修辞而不是技术细节）")
            else:
                print("结论: PASS —— 技术要素完整，文风改动可交付。")
    return not lost_any


def main() -> int:
    ap = argparse.ArgumentParser(description="改写保真校验")
    ap.add_argument("--before", nargs="+", required=True, help="改写前的原稿")
    ap.add_argument("--after", nargs="+", required=True, help="改写后的成稿")
    ap.add_argument("--quiet", action="store_true", help="只输出失败项")
    args = ap.parse_args()

    if len(args.before) != len(args.after):
        print("[error] --before 与 --after 数量必须一致（按顺序配对）", file=sys.stderr)
        return 2

    pairs = [(Path(b), Path(a)) for b, a in zip(args.before, args.after)]
    for b, a in pairs:
        if not b.is_file() or not a.is_file():
            print(f"[error] 文件不存在: {b if not b.is_file() else a}", file=sys.stderr)
            return 2

    results = [check_pair(b, a, args.quiet) for b, a in pairs]
    if not args.quiet:
        print(f"\n总结果: {sum(results)}/{len(results)} 通过"
              + ("" if all(results) else " —— 未通过的不要交付"))
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
