#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""档案升级判断：新样本加进来之后，到底哪些维度真的漂移了。

用法:
    python scripts/profile_diff.py --old reports/2026-11-01 --new reports/2026-12-01
    python scripts/profile_diff.py --old old/metrics.json --new new/metrics.json --strict

    --old / --new 可以是目录（目录下找 metrics.json）或 json 文件本身。
    --strict 有"高"级漂移时退出码为 1，方便脚本化。

输出:
    维度对照表（旧值 / 新值 / 变化 / 判定）+ 建议改档案的哪一节
    判定只有三档：高（该改档案）/ 中（可选）/ 无（别动）

设计原因:
    文风会漂移，但档案不能每次全量重写——全量重写会把上一轮的确认作废。
    本脚本只回答一个问题：新增样本后，哪些数字真的变了。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

SECTION = {
    "句长": "二、句法",
    "单句成段": "四、段落与节奏",
    "段长": "四、段落与节奏",
    "问句": "二、句法",
    "人称": "六、人称与语气",
    "过渡词": "三、词汇",
    "高频字串": "三、词汇",
    "标题": "五、结构模板",
    "代码块": "七、格式惯例",
    "列表": "四、段落与节奏",
}


def load(path_str: str) -> dict | None:
    p = Path(path_str)
    if p.is_dir():
        p = p / "metrics.json"
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def rel_level(old: float, new: float, mid: float = 0.15, high: float = 0.30) -> str:
    if old == 0:
        return "高" if new > 0 else "无"
    r = abs(new - old) / abs(old)
    if r >= high:
        return "高"
    if r >= mid:
        return "中"
    return "无"


def pt_level(old: float, new: float, mid: float = 8.0, high: float = 15.0) -> str:
    d = abs(new - old) * 100
    if d >= high:
        return "高"
    if d >= mid:
        return "中"
    return "无"


def density(value: int, chars: int) -> float:
    return value / max(chars / 1000.0, 0.001)


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def compare(o: dict, n: dict) -> list[tuple[str, str, str, str, str]]:
    rows: list[tuple[str, str, str, str, str]] = []

    def add(name: str, old, new, change: str, level: str):
        rows.append((name, str(old), str(new), change, level))

    add("句长·中位", f"{o['med_sent']:.0f} 字", f"{n['med_sent']:.0f} 字",
        f"{(n['med_sent'] - o['med_sent']):+.0f}", rel_level(o["med_sent"], n["med_sent"]))
    add("句长·P90", f"{o['p90_sent']:.0f} 字", f"{n['p90_sent']:.0f} 字",
        f"{(n['p90_sent'] - o['p90_sent']):+.0f}", rel_level(o["p90_sent"], n["p90_sent"]))
    add("单句成段", f"{o['single_sent_para_ratio'] * 100:.0f}%", f"{n['single_sent_para_ratio'] * 100:.0f}%",
        f"{(n['single_sent_para_ratio'] - o['single_sent_para_ratio']) * 100:+.0f}pt",
        pt_level(o["single_sent_para_ratio"], n["single_sent_para_ratio"]))
    add("段长·平均", f"{o['avg_para']:.0f} 字", f"{n['avg_para']:.0f} 字",
        f"{(n['avg_para'] - o['avg_para']):+.0f}", rel_level(o["avg_para"], n["avg_para"]))
    add("问句占比", f"{o['question_ratio'] * 100:.1f}%", f"{n['question_ratio'] * 100:.1f}%",
        f"{(n['question_ratio'] - o['question_ratio']) * 100:+.1f}pt",
        pt_level(o["question_ratio"], n["question_ratio"]))
    add("标题·平均字数", f"{o['heading_avg_len']:.1f}", f"{n['heading_avg_len']:.1f}",
        f"{(n['heading_avg_len'] - o['heading_avg_len']):+.1f}",
        rel_level(o["heading_avg_len"], n["heading_avg_len"]))
    add("标题·含问号", f"{o['headings_with_q'] * 100:.0f}%", f"{n['headings_with_q'] * 100:.0f}%",
        f"{(n['headings_with_q'] - o['headings_with_q']) * 100:+.0f}pt",
        pt_level(o["headings_with_q"], n["headings_with_q"]))

    o_f = density(o["fence"], o["cjk_chars"])
    n_f = density(n["fence"], n["cjk_chars"])
    add("代码块密度", f"{o_f:.2f}/千字", f"{n_f:.2f}/千字", f"{(n_f - o_f):+.2f}", rel_level(o_f, n_f))

    o_l = density(o["list_items"], o["cjk_chars"])
    n_l = density(n["list_items"], n["cjk_chars"])
    add("列表密度", f"{o_l:.2f}/千字", f"{n_l:.2f}/千字", f"{(n_l - o_l):+.2f}", rel_level(o_l, n_l))

    # 人称份额
    o_t = sum(o["person"].values()) or 1
    n_t = sum(n["person"].values()) or 1
    for w in ("我", "我们", "你", "你们", "咱", "大家"):
        os_ = o["person"].get(w, 0) / o_t
        ns_ = n["person"].get(w, 0) / n_t
        lv = pt_level(os_, ns_, mid=6.0, high=12.0)
        if lv != "无":
            add(f"人称·{w}", f"{os_ * 100:.0f}%", f"{ns_ * 100:.0f}%", f"{(ns_ - os_) * 100:+.0f}pt", lv)

    # 过渡词 Top5 变化
    o_tr = [w for w, _ in sorted(o["transitions"].items(), key=lambda kv: -kv[1])[:5]]
    n_tr = [w for w, _ in sorted(n["transitions"].items(), key=lambda kv: -kv[1])[:5]]
    if o_tr or n_tr:
        j = jaccard(set(o_tr), set(n_tr))
        lv = "高" if j <= 0.4 else ("中" if j <= 0.6 else "无")
        add("过渡词 Top5", "、".join(o_tr) or "—", "、".join(n_tr) or "—", f"重叠 {j * 100:.0f}%", lv)

    # 高频字串 Top15 变化
    o_ng = {g for g, _ in o["top_ngram"][:15]}
    n_ng = {g for g, _ in n["top_ngram"][:15]}
    if o_ng or n_ng:
        j = jaccard(o_ng, n_ng)
        lv = "高" if j <= 0.35 else ("中" if j <= 0.6 else "无")
        add("高频字串 Top15", f"{len(o_ng)} 个", f"{len(n_ng)} 个", f"重叠 {j * 100:.0f}%", lv)

    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="对比两份文风指标，判断哪些维度真的变了")
    ap.add_argument("--old", required=True, help="旧指标（目录或 metrics.json）")
    ap.add_argument("--new", required=True, help="新指标（目录或 metrics.json）")
    ap.add_argument("--strict", action="store_true", help="出现高级漂移时退出码 1")
    args = ap.parse_args()

    old, new = load(args.old), load(args.new)
    if old is None:
        print(f"[info] 旧指标不存在（{args.old}），这是首次建档，无需对比。")
        return 0
    if new is None:
        print(f"[error] 新指标不存在：{args.new}", file=sys.stderr)
        return 2

    print("=" * 78)
    print(f"旧样本 {old['doc_count']} 篇 / {old['cjk_chars']} 字（{old.get('generated', '?')}）")
    print(f"新样本 {new['doc_count']} 篇 / {new['cjk_chars']} 字（{new.get('generated', '?')}）")
    print("-" * 78)
    print(f"{'维度':<14}{'旧值':>12}{'新值':>12}{'变化':>10}   判定")
    rows = compare(old, new)
    for name, ov, nv, ch, lv in rows:
        if lv == "无":
            continue
        print(f"{name:<14}{ov:>12}{nv:>12}{ch:>10}   {lv}")

    drifted = [(n, lv) for n, _, _, _, lv in rows if lv != "无"]
    quiet = [n for n, _, _, _, lv in rows if lv == "无"]
    print("-" * 78)
    if not drifted:
        print("结论: 没有维度发生实质漂移 —— 档案不用改，新样本只是增加了置信度。")
        if quiet:
            print("稳定项：" + "、".join(quiet))
        return 0

    high = [n for n, lv in drifted if lv == "高"]
    mid = [n for n, lv in drifted if lv == "中"]
    print(f"结论: {len(drifted)} 项漂移（高 {len(high)} / 中 {len(mid)}）")
    if high:
        print("\n建议改档案（高）:")
        for n in high:
            base = re.split(r"[·\s]", n)[0]
            print(f"  - {n} → 改「{SECTION.get(base, '对应章节')}」")
    if mid:
        print("\n可选改档案（中）:")
        for n in mid:
            print(f"  - {n}")
    if quiet:
        print("\n保持不动（无漂移）：" + "、".join(quiet))
    print("\n提醒：只改上面列出的那几节，别全量重写档案 —— 全量重写等于把上一轮的确认作废。")
    return 1 if (args.strict and high) else 0


if __name__ == "__main__":
    raise SystemExit(main())
