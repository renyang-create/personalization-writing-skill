#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文风指纹统计预分析（纯标准库，不联网、不调模型、不装分词库）。

用法:
    python scripts/analyze_style.py --input samples-private --out style-report
    python scripts/analyze_style.py --input a.md b.txt --out style-report
    python scripts/analyze_style.py --input samples-private --out style-report --top 30

产出:
    <out>/metrics.md                 客观统计报告（可直接喂给模型或贴进档案）
    <out>/style-profile.draft.md     文风档案草稿（客观维度已填好，主观维度留 [待填]）

设计说明:
    模型对"平均句长 14 字还是 31 字"只能靠猜，本脚本负责"称重"。
    主观维度（幽默、立场、比喻来源）不归脚本管，留给 agent/人读样本后补。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

try:  # Windows 控制台中文输出
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*")
FENCE_RE = re.compile(r"```.*?```", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*)$", re.M)
LIST_RE = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", re.M)
QUOTE_RE = re.compile(r"^[ \t]*>[ \t]?", re.M)
URL_RE = re.compile(r"https?://\S+")
SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?])|\n+")
IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)

TRANSITIONS = [
    "其实", "说白了", "换句话说", "也就是说", "总之", "反正", "不过", "但是",
    "所以", "因此", "于是", "然后", "接着", "另外", "此外", "同时",
    "值得注意的是", "需要指出的是", "不难发现", "综上所述", "首先", "其次", "最后",
    "举个例子", "比如", "具体来说", "简单说", "归根结底", "反过来", "至于", "顺便",
]

PERSON_WORDS = ["我", "我们", "你", "你们", "咱", "大家", "本人"]

PUNCT_GROUPS = {
    "逗号 ，": "，",
    "句号 。": "。",
    "顿号 、": "、",
    "分号 ；": "；",
    "冒号 ：": "：",
    "问号 ？": "？",
    "感叹号 ！": "！",
    "破折号 ——": "——",
    "省略号 ……": "……",
    "括号 （）": "（）()",
    "引号 “”": "“”\"\"",
    "书名号 《》": "《》",
}

STOP_CHARS = set(
    "的了是在我你他她它这那就也都和有不是个上下来去说要对能为以于而之与及把被给让很更还又再才只没"
    "一二三四五六七八九十些什怎如何里外时候后会可以自己"
)

SENT_BUCKETS = [(0, 10, "≤10 字"), (11, 20, "11–20 字"), (21, 40, "21–40 字"),
                (41, 60, "41–60 字"), (61, 10 ** 9, ">60 字")]


# ----------------------------------------------------------------------------- 基础工具
def read_text(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def visible_len(s: str) -> int:
    return len(re.sub(r"\s+", "", s))


def pct(n: int, total: int, digits: int = 1) -> str:
    if not total:
        return "0%"
    return f"{n / total * 100:.{digits}f}%"


def quantile(values: list[int], q: float) -> float:
    if not values:
        return 0.0
    vs = sorted(values)
    if len(vs) == 1:
        return float(vs[0])
    pos = (len(vs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(vs) - 1)
    return vs[lo] + (vs[hi] - vs[lo]) * (pos - lo)


def load_docs(targets: list[str]) -> list[tuple[Path, str]]:
    files: list[Path] = []
    for t in targets:
        p = Path(t)
        if p.is_dir():
            for ext in ("*.md", "*.markdown", "*.txt"):
                files.extend(sorted(p.rglob(ext)))
        elif p.is_file():
            files.append(p)
        else:
            print(f"[warn] 跳过不存在的路径: {t}", file=sys.stderr)
    seen, docs = set(), []
    for f in files:
        key = str(f.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        docs.append((f, read_text(f)))
    return docs


# ----------------------------------------------------------------------------- 统计
def analyze(docs: list[tuple[Path, str]], top_n: int) -> dict:
    all_prose: list[str] = []          # 去掉代码块/图片的正文
    sent_lens: list[int] = []
    para_lens: list[int] = []
    para_opening: Counter = Counter()
    ngrams: Counter = Counter()
    ngram_docs: Counter = Counter()
    doc_rows = []

    total_fence = total_inline_code = total_headings = 0
    total_list_items = total_quotes = total_urls = 0
    heading_rows: list[tuple[int, str]] = []
    punct_counter: Counter = Counter()
    transition_counter: Counter = Counter()
    person_counter: Counter = Counter()
    question_sents = exclaim_sents = 0
    single_sent_paras = 0
    latin_words = 0
    cjk_chars = 0

    for path, raw in docs:
        text = raw.replace("\r\n", "\n").replace("\r", "\n")

        fences = FENCE_RE.findall(text)
        total_fence += len(fences)
        inline = INLINE_CODE_RE.findall(text)
        total_inline_code += len(inline)

        doc_headings = HEADING_RE.findall(text)
        for m in HEADING_RE.finditer(text):
            heading_rows.append((len(m.group(1)), m.group(2).strip()))
        total_headings += len(doc_headings)
        total_list_items += len(LIST_RE.findall(text))
        total_quotes += len(QUOTE_RE.findall(text))
        total_urls += len(URL_RE.findall(text))

        prose = FENCE_RE.sub("\n\n", text)
        prose = HTML_COMMENT_RE.sub("", prose)
        prose = IMG_RE.sub("", prose)
        prose = LINK_RE.sub(r"\1", prose)
        prose = INLINE_CODE_RE.sub("", prose)
        prose = HEADING_RE.sub("", prose)
        prose = LIST_RE.sub("", prose)
        prose = QUOTE_RE.sub("", prose)

        doc_cjk = len(CJK_RE.findall(prose))
        doc_latin = len(LATIN_WORD_RE.findall(prose))
        cjk_chars += doc_cjk
        latin_words += doc_latin

        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", prose) if p.strip()]
        doc_sents: list[str] = []
        for p in paragraphs:
            flat = re.sub(r"\n+", "", p)
            plen = visible_len(flat)
            if plen:
                para_lens.append(plen)
                opens = "".join(CJK_RE.findall(flat))[:4]
                if len(opens) >= 2:
                    para_opening[opens] += 1
            sents = [s.strip() for s in SENT_SPLIT_RE.split(p) if s.strip()]
            sents = [s for s in sents if visible_len(s) >= 2]
            if len(sents) == 1:
                single_sent_paras += 1
            doc_sents.extend(sents)

        for s in doc_sents:
            sent_lens.append(visible_len(s))
            if s.rstrip().endswith(("？", "?")):
                question_sents += 1
            if s.rstrip().endswith(("！", "!")):
                exclaim_sents += 1

        for ch in prose:
            if ch in "，。、；：？！“”《》（）":
                punct_counter[ch] += 1
        punct_counter["——"] += prose.count("——")
        punct_counter["……"] += prose.count("……")
        punct_counter["()"] += prose.count("(")

        for w in TRANSITIONS:
            c = prose.count(w)
            if c:
                transition_counter[w] += c
        for w in PERSON_WORDS:
            c = prose.count(w)
            if c:
                person_counter[w] += c

        doc_grams: Counter = Counter()
        for run in re.findall(r"[\u4e00-\u9fff]{2,}", prose):
            for n in (2, 3, 4):
                for i in range(len(run) - n + 1):
                    g = run[i:i + n]
                    if all(ch in STOP_CHARS for ch in g):
                        continue
                    doc_grams[g] += 1
        for g, c in doc_grams.items():
            ngrams[g] += c
            ngram_docs[g] += 1

        all_prose.append(prose)
        doc_rows.append({
            "name": path.name,
            "chars": doc_cjk + doc_latin,
            "cjk": doc_cjk,
            "paras": len(paragraphs),
            "sents": len(doc_sents),
            "avg_sent": round(sum(visible_len(s) for s in doc_sents) / len(doc_sents), 1) if doc_sents else 0,
        })

    n_sent = len(sent_lens)
    n_para = len(para_lens)
    metrics = {
        "doc_count": len(docs),
        "cjk_chars": cjk_chars,
        "latin_words": latin_words,
        "doc_rows": doc_rows,
        "sent_count": n_sent,
        "avg_sent": sum(sent_lens) / n_sent if n_sent else 0,
        "med_sent": quantile(sent_lens, 0.5),
        "p25_sent": quantile(sent_lens, 0.25),
        "p90_sent": quantile(sent_lens, 0.9),
        "max_sent": max(sent_lens) if sent_lens else 0,
        "sent_buckets": [(label, lo, hi) for lo, hi, label in SENT_BUCKETS],
        "para_count": n_para,
        "avg_para": sum(para_lens) / n_para if n_para else 0,
        "med_para": quantile(para_lens, 0.5),
        "max_para": max(para_lens) if para_lens else 0,
        "single_sent_para_ratio": single_sent_paras / n_para if n_para else 0,
        "question_ratio": question_sents / n_sent if n_sent else 0,
        "exclaim_ratio": exclaim_sents / n_sent if n_sent else 0,
        "punct": punct_counter,
        "transitions": transition_counter,
        "person": person_counter,
        "fence": total_fence,
        "inline_code": total_inline_code,
        "headings": total_headings,
        "heading_rows": heading_rows,
        "list_items": total_list_items,
        "quotes": total_quotes,
        "urls": total_urls,
        "top_ngram": pick_ngrams(ngrams, ngram_docs, len(docs), top_n),
        "para_opening": para_opening.most_common(12),
        "per_k": max(cjk_chars, 1) / 1000.0,
    }
    return metrics


def pick_ngrams(counter: Counter, doc_freq: Counter, doc_count: int,
                top_n: int) -> list[tuple[str, int]]:
    """挑高频字串：要求跨文档复现 + 去子串冗余，压掉单句重复造成的噪声。"""
    min_doc = 1 if doc_count <= 1 else max(2, round(doc_count * 0.34))
    items = sorted(counter.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    kept: list[tuple[str, int]] = []
    for g, c in items:
        if c < 3:
            break
        if doc_freq.get(g, 0) < min_doc:
            continue
        if any(g != k and g in k for k, _ in kept):
            continue
        kept.append((g, c))
        if len(kept) >= top_n:
            break
    return kept


def suggestion(m: dict) -> list[str]:
    out = []
    avg, med, p90 = m["avg_sent"], m["med_sent"], m["p90_sent"]
    if med and med <= 18:
        out.append(f"短句流：句长中位 {med:.0f} 字，改写时以 15 字上下为主，超 40 字必拆。")
    elif med and med <= 30:
        out.append(f"中等句长：中位 {med:.0f} 字，允许 20~35 字的解释句，超 {p90:.0f} 字拆开。")
    else:
        out.append(f"长句流：中位 {med:.0f} 字，以复合句为主，改写时保留多分句结构，别硬拆成短句。")
    if m["single_sent_para_ratio"] >= 0.25:
        out.append(f"爱用单句成段（{m['single_sent_para_ratio'] * 100:.0f}%），用于压节奏与下判断。")
    elif m["single_sent_para_ratio"] <= 0.05:
        out.append("几乎不用单句成段，段落都是多句成块，改写时别乱加一句话段落。")
    else:
        out.append(f"单句成段比例 {m['single_sent_para_ratio'] * 100:.0f}%，适量。")
    if m["avg_para"] > 150:
        out.append(f"段落偏长（平均 {m['avg_para']:.0f} 字），改写时不要切成碎片段，保持整块推进。")
    else:
        out.append(f"段落偏短（平均 {m['avg_para']:.0f} 字），单段控制在 {int(m['avg_para'] * 1.6)} 字以内。")
    if m["question_ratio"] >= 0.08:
        out.append(f"常用问句推进（{m['question_ratio'] * 100:.1f}%），可保留自问自答句式。")
    else:
        out.append(f"少用问句（{m['question_ratio'] * 100:.1f}%），改写时不要加设问。")
    fav = [w for w, _ in m["transitions"].most_common(5)]
    if fav:
        out.append("过渡词偏好：" + "、".join(fav) + "。")
    banned = [w for w in ("值得注意的是", "综上所述", "不难发现", "首先", "总之")
              if m["transitions"].get(w, 0) == 0]
    if banned:
        out.append("样本中零出现（建议列为禁用词）：" + "、".join(banned) + "。")
    ph = m["person"]
    total_person = sum(ph.values()) or 1
    if ph:
        order = "、".join(f"{w}({c / total_person * 100:.0f}%)" for w, c in ph.most_common(4))
        out.append("人称分布：" + order + "。")
    return out


# ----------------------------------------------------------------------------- 渲染
def render_metrics(m: dict) -> str:
    L: list[str] = []
    a = L.append
    a("# 文风指纹统计报告")
    a("")
    a(f"> 生成时间：{dt.datetime.now():%Y-%m-%d %H:%M}　样本：{m['doc_count']} 篇　"
      f"汉字 {m['cjk_chars']}　英文词 {m['latin_words']}")
    a("> 本报告只含可量化指标。主观维度请按 `references/style-dimensions.md` 补。")
    a("")

    a("## 1. 语料概览")
    a("")
    a("| 文件 | 字数 | 段落 | 句子 | 平均句长 |")
    a("| --- | ---: | ---: | ---: | ---: |")
    for r in m["doc_rows"]:
        a(f"| {r['name']} | {r['chars']} | {r['paras']} | {r['sents']} | {r['avg_sent']} |")
    a("")

    a("## 2. 句法")
    a("")
    a("| 指标 | 数值 |")
    a("| --- | ---: |")
    a(f"| 句子总数 | {m['sent_count']} |")
    a(f"| 平均句长 | {m['avg_sent']:.1f} 字 |")
    a(f"| 句长中位数 | {m['med_sent']:.0f} 字 |")
    a(f"| 句长 P25 / P90 | {m['p25_sent']:.0f} / {m['p90_sent']:.0f} 字 |")
    a(f"| 最长句 | {m['max_sent']} 字 |")
    a(f"| 疑问句占比 | {m['question_ratio'] * 100:.1f}% |")
    a(f"| 感叹句占比 | {m['exclaim_ratio'] * 100:.1f}% |")
    a("")
    a("句长分布：")
    a("")
    a("| 区间 | 句数 | 占比 |")
    a("| --- | ---: | ---: |")
    buckets = bucket_count(m)
    for label, lo, hi in m["sent_buckets"]:
        c = buckets[label]
        a(f"| {label} | {c} | {pct(c, m['sent_count'])} |")
    a("")

    a("## 3. 段落与节奏")
    a("")
    a("| 指标 | 数值 |")
    a("| --- | ---: |")
    a(f"| 段落总数 | {m['para_count']} |")
    a(f"| 平均段长 | {m['avg_para']:.0f} 字 |")
    a(f"| 段长中位数 | {m['med_para']:.0f} 字 |")
    a(f"| 最长段 | {m['max_para']} 字 |")
    a(f"| 单句成段占比 | {m['single_sent_para_ratio'] * 100:.1f}% |")
    a("")

    a("## 4. 标点习惯（每千字）")
    a("")
    a("| 标点 | 次数 | 每千字 |")
    a("| --- | ---: | ---: |")
    for label, chars in PUNCT_GROUPS.items():
        if label.startswith("破折号"):
            c = m["punct"].get("——", 0)
        elif label.startswith("省略号"):
            c = m["punct"].get("……", 0)
        else:
            c = sum(m["punct"].get(ch, 0) for ch in chars if len(ch) == 1)
        a(f"| {label} | {c} | {c / m['per_k']:.1f} |")
    a("")

    a("## 5. 人称")
    a("")
    a("| 人称 | 次数 | 每千字 |")
    a("| --- | ---: | ---: |")
    for w, c in m["person"].most_common():
        a(f"| {w} | {c} | {c / m['per_k']:.1f} |")
    if not m["person"]:
        a("| — | 0 | 0 |")
    a("")

    a("## 6. 过渡词 / 口头禅")
    a("")
    a("| 词 | 次数 | 每千字 |")
    a("| --- | ---: | ---: |")
    for w, c in m["transitions"].most_common(20):
        a(f"| {w} | {c} | {c / m['per_k']:.1f} |")
    if not m["transitions"]:
        a("| — | 0 | 0 |")
    a("")

    a("## 7. 结构（标题 / 列表 / 代码）")
    a("")
    a("| 指标 | 数值 |")
    a("| --- | ---: |")
    a(f"| 标题总数 | {len(m['heading_rows'])} |")
    a(f"| 代码块 | {m['fence']} |")
    a(f"| 行内代码 | {m['inline_code']} |")
    a(f"| 列表项 | {m['list_items']} |")
    a(f"| 引用块行 | {m['quotes']} |")
    a(f"| 链接 | {m['urls']} |")
    a("")
    if m["heading_rows"]:
        h_len = [visible_len(t) for _, t in m["heading_rows"]]
        with_num = sum(1 for _, t in m["heading_rows"] if re.search(r"\d", t))
        with_q = sum(1 for _, t in m["heading_rows"] if "？" in t or "?" in t)
        with_colon = sum(1 for _, t in m["heading_rows"] if "：" in t or ":" in t)
        with_latin = sum(1 for _, t in m["heading_rows"] if LATIN_WORD_RE.search(t))
        n = len(m["heading_rows"])
        a("| 标题指标 | 数值 |")
        a("| --- | ---: |")
        a(f"| 平均标题字数 | {sum(h_len) / n:.1f} |")
        a(f"| 含数字 | {pct(with_num, n)} |")
        a(f"| 含问号 | {pct(with_q, n)} |")
        a(f"| 含冒号 | {pct(with_colon, n)} |")
        a(f"| 含英文 | {pct(with_latin, n)} |")
        a("")
        a("标题样例：")
        for lv, t in m["heading_rows"][:10]:
            a(f"- H{lv}　{t}")
        a("")

    a("## 8. 高频字串（文风指纹候选）")
    a("")
    a("> 机器只做统计，请自行剔除技术名词，只保留有风格语义的。")
    a("")
    a("| 字串 | 次数 |")
    a("| --- | ---: |")
    for g, c in m["top_ngram"]:
        a(f"| {g} | {c} |")
    if not m["top_ngram"]:
        a("| （无，样本过少） | 0 |")
    a("")

    a("## 9. 段落开头模式")
    a("")
    a("| 开头 | 次数 |")
    a("| --- | ---: |")
    for g, c in m["para_opening"]:
        a(f"| {g}… | {c} |")
    a("")

    a("## 10. 机器建议（供建档时参考，仍需人工确认）")
    a("")
    for s in suggestion(m):
        a(f"- {s}")
    a("")
    return "\n".join(L)


def bucket_count(m: dict) -> dict:
    """按句长区间统计（依赖 analyze 时未保存明细，这里用重算简化：从 metrics 记录推算）。"""
    return m.get("_buckets", {})


def render_draft(m: dict) -> str:
    s = "\n".join(f"- {x}" for x in suggestion(m))
    return f"""---
name: 我的文风（草稿）
slug: my-style
samples: {m['doc_count']} 篇 / {m['cjk_chars']} 字
version: 1
updated: {dt.datetime.now():%Y-%m-%d}
confidence: 低（主观维度未填）
---

# 个人文风档案（脚本草稿）

> 客观维度已由 `scripts/analyze_style.py` 填好；标 `[待填]` 的必须读过样本后补齐，否则不要使用本档案。
> 补齐后请删掉本段说明，并把 frontmatter 里的 `confidence` 改为 中 / 高。

## 一、一句话风格

[待填] 用一句人话概括：像谁在什么场合跟你说话。

## 二、句法

- 句长：中位 {m['med_sent']:.0f} 字，P90 {m['p90_sent']:.0f} 字，平均 {m['avg_sent']:.1f} 字
- 拆并规则：[待填] 超过多少字必须拆；连续短句是否合并
- 单句成段：占 {m['single_sent_para_ratio'] * 100:.0f}%，[待填] 用在哪（转折/结论/开头）
- 问句：占 {m['question_ratio'] * 100:.1f}%，[待填] 用途（自问自答/反问/悬念）
- 连接方式：[待填] 靠虚词还是靠语序
- 被动与无主句：[待填]

## 三、词汇

**偏好词表**（从下面候选里挑，剔除技术名词，标注场景）

{chr(10).join(f"- {g}（{c} 次）" for g, c in m['top_ngram'][:12]) or '- [待填]'}

**禁用词（硬禁）**：[待填] 参考候选：值得注意的是、综上所述、不难发现、让我们一起、赋能、闭环

**术语处理**：[待填]
**口语度**：[待填] x/5
**中英混排**：[待填]

## 四、段落与节奏

- 段长：平均 {m['avg_para']:.0f} 字，中位 {m['med_para']:.0f} 字，最长 {m['max_para']} 字 → [待填] 上限定多少
- 段落功能配比：[待填]
- 举例密度：[待填] 每千字几个，什么形态
- 列表密度：样本共 {m['list_items']} 个列表项（每千字 {m['list_items'] / m['per_k']:.1f}） → [待填]
- 加粗频率：[待填]

## 五、结构模板

- 标题：共 {len(m['heading_rows'])} 个标题 → [待填] 写法规则（字数/是否带数字/标点）
- 开头套路：[待填]
- 正文顺序：[待填] 先结论还是先过程
- 过渡钩子：[待填]
- 结尾套路：[待填]

## 六、人称与语气

- 人称分布：{("、".join(f"{w}({c}%)" for w, c in [(w, round(c / (sum(m['person'].values()) or 1) * 100)) for w, c in m['person'].most_common(4)])) or '[待填]'}
- 断言强度：[待填]
- 情绪与幽默：[待填]
- 立场与评论：[待填]

## 七、格式惯例

- 代码块：样本 {m['fence']} 个代码块、{m['inline_code']} 处行内代码 → [待填] 是否带语言标记/是否写注释
- 视觉标记：[待填] emoji / 分隔线 / 表格
- 篇幅：[待填] 单篇字数区间

## 八、我最不想要的写法（反例）

[待填] 列 3~5 条，越具体越好。

## 九、证据摘录（仅校准，改写时禁止照搬）

[待填] 从样本摘 3 句最能代表文风的原句。

## 十、置信度说明

- 高置信：句长、段长、单句成段比例、人称分布、列表密度（脚本统计）
- 中置信：[待填]
- 低置信：[待填]

## 机器建议

{s}
"""


def build_summary(m: dict) -> dict:
    """给 profile_diff.py 用的机器可读摘要（只放标量与短列表）。"""
    rows = m["heading_rows"]
    h_len = [visible_len(t) for _, t in rows] or [0]
    n_h = len(rows) or 1
    return {
        "generated": f"{dt.datetime.now():%Y-%m-%dT%H:%M:%S}",
        "doc_count": m["doc_count"],
        "cjk_chars": m["cjk_chars"],
        "latin_words": m["latin_words"],
        "files": [r["name"] for r in m["doc_rows"]],
        "avg_sent": round(m["avg_sent"], 2),
        "med_sent": round(m["med_sent"], 2),
        "p25_sent": round(m["p25_sent"], 2),
        "p90_sent": round(m["p90_sent"], 2),
        "avg_para": round(m["avg_para"], 2),
        "med_para": round(m["med_para"], 2),
        "max_para": m["max_para"],
        "single_sent_para_ratio": round(m["single_sent_para_ratio"], 4),
        "question_ratio": round(m["question_ratio"], 4),
        "exclaim_ratio": round(m["exclaim_ratio"], 4),
        "fence": m["fence"],
        "inline_code": m["inline_code"],
        "list_items": m["list_items"],
        "quotes": m["quotes"],
        "headings": len(rows),
        "heading_avg_len": round(sum(h_len) / n_h, 2),
        "headings_with_num": round(sum(1 for _, t in rows if re.search(r"\d", t)) / n_h, 4),
        "headings_with_q": round(sum(1 for _, t in rows if "？" in t or "?" in t) / n_h, 4),
        "person": dict(m["person"]),
        "transitions": dict(m["transitions"]),
        "top_ngram": [[g, c] for g, c in m["top_ngram"]],
        "buckets": dict(m.get("_buckets", {})),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="文风指纹统计预分析（纯标准库）")
    ap.add_argument("--input", nargs="+", required=True, help="样本文件或目录，可多个")
    ap.add_argument("--out", default="style-report", help="输出目录，默认 style-report")
    ap.add_argument("--top", type=int, default=25, help="高频字串数量，默认 25")
    args = ap.parse_args()

    docs = load_docs(args.input)
    if not docs:
        print("[error] 没读到任何样本文件（支持 .md / .txt）", file=sys.stderr)
        return 2

    m = analyze(docs, args.top)
    # 句长分桶（需要明细，analyze 中未保留，这里重算一次以保证准确性）
    m["_buckets"] = _recount_buckets(docs)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.md").write_text(render_metrics(m), encoding="utf-8")
    (out_dir / "style-profile.draft.md").write_text(render_draft(m), encoding="utf-8")
    summary = build_summary(m)
    (out_dir / "metrics.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[ok] {m['doc_count']} 篇 / {m['cjk_chars']} 汉字 / {m['sent_count']} 句")
    print(f"[ok] 句长中位 {m['med_sent']:.0f} 字，段长平均 {m['avg_para']:.0f} 字，"
          f"单句成段 {m['single_sent_para_ratio'] * 100:.0f}%")
    print(f"[ok] 输出：{out_dir / 'metrics.md'}")
    print(f"[ok] 输出：{out_dir / 'style-profile.draft.md'}")
    print(f"[ok] 输出：{out_dir / 'metrics.json'}")
    return 0


def _recount_buckets(docs: list[tuple[Path, str]]) -> dict:
    counts = {label: 0 for _, _, label in SENT_BUCKETS}
    for _, raw in docs:
        text = raw.replace("\r\n", "\n")
        prose = FENCE_RE.sub("\n\n", text)
        prose = INLINE_CODE_RE.sub("", prose)
        prose = HEADING_RE.sub("", prose)
        for para in re.split(r"\n\s*\n", prose):
            for s in SENT_SPLIT_RE.split(para):
                s = s.strip()
                if visible_len(s) < 2:
                    continue
                ln = visible_len(s)
                for lo, hi, label in SENT_BUCKETS:
                    if lo <= ln <= hi:
                        counts[label] += 1
                        break
    return counts


if __name__ == "__main__":
    raise SystemExit(main())
