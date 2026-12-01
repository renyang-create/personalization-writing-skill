#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收样本：把拖进来的文章（docx / txt / md / html）洗成干净的 .md，落进样本目录。

用法:
    python scripts/ingest.py --input "拖进来的文件.docx"
    python scripts/ingest.py --input 下载目录 --dest samples --tag "掘金-老王"
    python scripts/ingest.py --input a.docx b.txt --dry-run     # 只看会落成什么，不写盘

做四件事:
    1. 从 docx / html 里抽正文（去掉样式、脚本、Word 的 XML 标签）
    2. 清掉 BOM、零宽字符、行尾空格，压掉 3 行以上的空行
    3. 按 "序号-关键词.md" 命名落盘，不覆盖已有样本
    4. 报告每篇字数与累计样本量，样本不足时直接提醒

只依赖标准库，不联网。
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import re
import sys
import zipfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

SUPPORTED = {".md", ".markdown", ".txt", ".html", ".htm", ".docx"}
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
ZERO_WIDTH = dict.fromkeys(map(ord, "\ufeff\u200b\u200c\u200d\ufeff"), None)


# ----------------------------------------------------------------------------- 抽取
def from_docx(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n == "word/document.xml"]
        if not names:
            raise ValueError("不是有效的 docx（缺 word/document.xml）")
        xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
    xml = xml.replace("</w:p>", "\n")
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    return html.unescape(xml)


def from_html(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", "", raw)
    raw = re.sub(r"(?i)<br\s*/?>", "\n", raw)
    raw = re.sub(r"(?i)</(p|div|h[1-6]|li|tr|blockquote)>", "\n", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    return html.unescape(raw)


def from_plain(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def extract(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return from_docx(path)
    if suffix in {".html", ".htm"}:
        return from_html(path)
    return from_plain(path)


# ----------------------------------------------------------------------------- 清洗
def clean(text: str) -> str:
    text = text.translate(ZERO_WIDTH)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u3000\u3000", "\u3000")          # Word 首行缩进
    text = "\n".join(ln.rstrip() for ln in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return text.strip() + "\n"


def slugify(text: str, limit: int = 24) -> str:
    s = re.sub(r"[\\/:*?\"<>|\s\u3000]+", "-", text.strip())
    s = re.sub(r"[^\w\u4e00-\u9fff\-]", "", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s[:limit] or "sample"


def sanitize(name: str) -> str:
    """清洗文件名里的非法字符（Windows 不允许 \\ / : * ? " < > |）。"""
    s = re.sub(r"[\\/:*?\"<>|]", "-", name)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s or "untitled"


# ----------------------------------------------------------------------------- 落盘
def target_name(dest: Path, src: Path, text: str) -> Path:
    existing = len([p for p in dest.glob("*.md")]) if dest.is_dir() else 0
    idx = existing + 1
    keyword = sanitize(src.stem)[:40]
    while True:
        cand = dest / f"{idx:02d}-{keyword}.md"
        if not cand.exists():
            return cand
        idx += 1


def collect_inputs(items: list[str]) -> list[Path]:
    files: list[Path] = []
    for it in items:
        p = Path(it)
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.suffix.lower() in SUPPORTED:
                    files.append(f)
        elif p.is_file():
            if p.suffix.lower() in SUPPORTED:
                files.append(p)
            else:
                print(f"[skip] 不支持的格式: {p.name}", file=sys.stderr)
        else:
            print(f"[warn] 找不到: {it}", file=sys.stderr)
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description="把文章收进样本目录（docx/txt/md/html → md）")
    ap.add_argument("--input", nargs="+", required=True, help="文件或目录，可多个")
    ap.add_argument("--dest", default="samples", help="样本目录，默认 samples")
    ap.add_argument("--tag", default="", help="来源备注，写进文件头注释")
    ap.add_argument("--dry-run", action="store_true", help="只报告，不写盘")
    ap.add_argument("--keep-name", action="store_true", help="保留原文件名，不编号")
    args = ap.parse_args()

    files = collect_inputs(args.input)
    if not files:
        print("[error] 没有可处理的文件（支持 .docx .txt .md .html）", file=sys.stderr)
        return 2

    dest = Path(args.dest)
    if not args.dry_run:
        dest.mkdir(parents=True, exist_ok=True)

    stamp = f"{dt.datetime.now():%Y-%m-%d %H:%M}"
    total_cjk = 0
    written = 0
    for src in files:
        try:
            raw = extract(src)
        except Exception as exc:  # noqa: BLE001
            print(f"[fail] {src.name}: {exc}", file=sys.stderr)
            continue
        text = clean(raw)
        cjk = len(CJK_RE.findall(text))
        total_cjk += cjk

        head = f"<!-- source: {sanitize(src.name)} | ingested: {stamp}"
        if args.tag:
            head += f" | tag: {args.tag}"
        head += " -->\n\n"
        body = head + text

        out = (dest / f"{sanitize(src.stem)[:40]}.md") if args.keep_name else target_name(dest, src, text)
        flag = "短样本" if cjk < 300 else "ok"
        print(f"[{flag}] {src.name} → {out.name}（汉字 {cjk}）")
        if args.dry_run:
            continue
        out.write_text(body, encoding="utf-8")
        written += 1

    if args.dry_run:
        print("\n[dry-run] 未写盘。累计汉字 " + str(total_cjk))
        return 0

    have = sorted(dest.glob("*.md"))
    have_cjk = 0
    for p in have:
        have_cjk += len(CJK_RE.findall(p.read_text(encoding="utf-8", errors="ignore")))
    print(f"\n[ok] 本次写入 {written} 篇；样本目录共 {len(have)} 篇 / 汉字 {have_cjk}")
    if len(have) < 3 or have_cjk < 1500:
        print("[warn] 样本量偏少（建议 ≥3 篇且 ≥1500 字），此时档案置信度低，"
              "只提取高置信维度（句长、段长、人称）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
