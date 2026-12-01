#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把填好的个人文风档案渲染成多环境可用的专属 skill。

用法:
    python scripts/build_personal_skill.py --profile style-profile.md --out ./out
    python scripts/build_personal_skill.py --profile style-profile.md --name "老王的技术博客" --slug laowang
    python scripts/build_personal_skill.py --profile style-profile.md --allow-incomplete   # 草稿也能先看效果

产出（out/<slug>/）:
    SKILL.md                          Agent Skills 规范（Claude Code / CodeBuddy / Codex / Gemini CLI）
    PROFILE.md                        档案副本，供 agent 查阅
    prompts/AGENTS.md                 Codex CLI / Cursor / Jules 等读 AGENTS.md 的工具
    prompts/copilot-instructions.md   GitHub Copilot（.github/copilot-instructions.md）
    prompts/cursor/writing-style.mdc  Cursor 规则（.cursor/rules/）
    prompts/system-prompt.md          任意 LLM 的 system prompt（API / 自建客户端）
    prompts/chatgpt-instructions.md   ChatGPT 自定义指令（≤1400 字）+ Project 说明
    prompts/one-shot.md               命令行/批处理用的一次性提示词
    INSTALL.md                        每个文件放哪里、怎么生效
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

PLACEHOLDER_DONE_MARK = "[待填"


# ----------------------------------------------------------------------------- 档案解析
def split_front_matter(text: str) -> tuple[dict, str]:
    text = text.replace("\r\n", "\n")
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            raw = text[4:end]
            body = text[end + 4:].lstrip("\n")
            meta = {}
            for line in raw.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"').strip("'")
            return meta, body
    return {}, text


def first_heading(body: str) -> str:
    m = re.search(r"^#\s+(.+)$", body, re.M)
    return m.group(1).strip() if m else ""


def slugify(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"[\s\u3000]+", "-", s)
    s = re.sub(r"[^\w\u4e00-\u9fff\-]+", "", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    # 纯中文 slug 对命令行不友好，退化为 time-free 兜底
    if not re.search(r"[a-z0-9]", s):
        s = "my-style"
    return s or "my-style"


def compact_profile(body: str, limit: int | None = None) -> str:
    """压缩档案：保留标题与要点，表格转成短句，丢弃引用块与空行。"""
    out: list[str] = []
    for raw in body.splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith(">"):
            continue
        if s.startswith("#"):
            out.append(s)
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            cells = [c for c in cells if c]
            if cells and cells[0] in ("词/句式", "字串", "指标", "词", "文件"):
                continue
            out.append("- " + "：".join(cells))
            continue
        if s.startswith("```"):
            continue
        out.append(s)
    txt = "\n".join(out)
    if limit and len(txt) > limit:
        cut = txt[: limit - 40]
        cut = cut[: cut.rfind("\n")] if "\n" in cut else cut
        txt = cut + "\n（档案较长，此处已截断；完整版见 PROFILE.md）"
    return txt


# ----------------------------------------------------------------------------- 渲染
def demote_headings(text: str, levels: int = 1) -> str:
    """档案正文嵌进模板时整体降级标题，避免与模板的 H1/H2 打架。"""
    prefix = "#" * levels
    out = []
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})(\s+)", line)
        if m and len(m.group(1)) + levels <= 6:
            out.append(prefix + line)
        else:
            out.append(line)
    return "\n".join(out)


def render(template: str, mapping: dict) -> str:
    out = template
    for k, v in mapping.items():
        out = out.replace("{{" + k + "}}", v)
    return out


def build(profile_path: Path, name: str | None, slug: str | None,
          out_dir: Path, tpl_dir: Path, allow_incomplete: bool) -> int:
    raw = profile_path.read_text(encoding="utf-8")
    meta, body = split_front_matter(raw)

    resolved_name = name or meta.get("name") or first_heading(body) or "我的文风"
    resolved_slug = slug or meta.get("slug") or slugify(resolved_name)

    if PLACEHOLDER_DONE_MARK in body and not allow_incomplete:
        n = body.count(PLACEHOLDER_DONE_MARK)
        print(f"[error] 档案里还有 {n} 处 {PLACEHOLDER_DONE_MARK}] 没填。", file=sys.stderr)
        print("        先按 references/style-dimensions.md 补齐；只想看渲染效果就加 --allow-incomplete。",
              file=sys.stderr)
        return 3
    if PLACEHOLDER_DONE_MARK in body:
        print(f"[warn] 档案含 {body.count(PLACEHOLDER_DONE_MARK)} 处未填项，产物仅用于预览。",
              file=sys.stderr)

    mapping = {
        "NAME": resolved_name,
        "SLUG": resolved_slug,
        "VERSION": meta.get("version", "1"),
        "DATE": meta.get("updated", f"{dt.datetime.now():%Y-%m-%d}"),
        "SAMPLES": meta.get("samples", "未标注"),
        "CONFIDENCE": meta.get("confidence", "未标注"),
        "PROFILE_BODY": demote_headings(body.strip(), 2),
        "PROFILE_COMPACT": demote_headings(compact_profile(body), 2),
        # ChatGPT 自定义指令单框约 1500 字符，留出说明文字的余量
        "PROFILE_TINY": demote_headings(compact_profile(body, limit=1000), 2),
    }

    skill_tpl = tpl_dir / "personal-skill.template.md"
    if not skill_tpl.exists():
        print(f"[error] 找不到模板：{skill_tpl}", file=sys.stderr)
        return 2

    target = out_dir / resolved_slug
    (target / "prompts" / "cursor").mkdir(parents=True, exist_ok=True)

    files: list[tuple[Path, str]] = []
    files.append((target / "SKILL.md", render(skill_tpl.read_text(encoding="utf-8"), mapping)))
    files.append((target / "PROFILE.md", body.strip() + "\n"))

    env = tpl_dir / "env"
    for src, dst in [
        ("instructions.template.md", "prompts/system-prompt.md"),
        ("copilot.template.md", "prompts/copilot-instructions.md"),
        ("agents.template.md", "prompts/AGENTS.md"),
        ("cursor.template.mdc", "prompts/cursor/writing-style.mdc"),
        ("one-shot.template.md", "prompts/one-shot.md"),
        ("chatgpt.template.md", "prompts/chatgpt-instructions.md"),
        ("install.template.md", "INSTALL.md"),
    ]:
        p = env / src
        if not p.exists():
            print(f"[warn] 缺模板 {src}，跳过 {dst}", file=sys.stderr)
            continue
        files.append((target / dst, render(p.read_text(encoding="utf-8"), mapping)))

    for path, content in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"[ok] {path.relative_to(out_dir.parent)}")

    print(f"[ok] 共 {len(files)} 个文件 → {target}")
    print(f"[ok] 档案：{resolved_name}（{resolved_slug}，置信度 {mapping['CONFIDENCE']}）")
    return 0


def main() -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="渲染多环境专属文风 skill")
    ap.add_argument("--profile", default="style-profile.md", help="档案文件，默认 style-profile.md")
    ap.add_argument("--name", default=None, help="覆盖档案里的 name")
    ap.add_argument("--slug", default=None, help="覆盖 slug（输出目录名）")
    ap.add_argument("--out", default="out", help="输出目录，默认 out")
    ap.add_argument("--templates", default=str(here.parent / "templates"), help="模板目录")
    ap.add_argument("--allow-incomplete", action="store_true", help="档案有未填项也生成（仅预览）")
    args = ap.parse_args()

    profile = Path(args.profile)
    if not profile.is_file():
        print(f"[error] 找不到档案：{profile}", file=sys.stderr)
        return 2
    return build(profile, args.name, args.slug, Path(args.out),
                 Path(args.templates), args.allow_incomplete)


if __name__ == "__main__":
    raise SystemExit(main())
