---
name: personalization-writing-skill
description: 把用户自己喜欢的文章学习成一套可复用的"个人文风档案"，并把 AI 生成的技术博客/技术文档改写成带此个人文风的成稿。当用户说"学我的文风""按我喜欢的风格写""提取文风""生成我的风格 skill""把这篇文章改成我的风格""批量改写博客文风""去 AI 味"，或直接把文章文件拖/贴进来并说"这是我的文章""新增样本""升级我的文风""学一下这篇"时使用。
license: MIT
metadata:
  version: "1.0.0"
  languages: "zh, en"
---

# 个人文风加工 Skill

核心主张：**文风不是让模型"自由发挥"，而是从用户自己的样本里量化出来，再按档案机械执行。**

```
用户偏好文章 ──► 建档(PROFILE) ──► 个人文风档案 style-profile.md ──► 生成专属 skill
                                                              │
AI 技术博客草稿 ──► 加工(REWRITE) ◄───────────────────────────┘ ──► 带个人文风的成稿
```

本 skill 只有两个模式，先判断用户要哪一个：

| 触发信号 | 模式 | 目标 |
| --- | --- | --- |
| "我给你几篇文章，学一下我的风格"、手里有 1~20 篇样本 | **PROFILE 建档** | 产出 `style-profile.md` + 专属 skill 产物 |
| "把这篇文章改成我的风格"、已有档案或已建档 | **REWRITE 加工** | 产出保留技术事实的成稿 + 校验报告 |

若用户只给样本、没说用途，默认先建档，再问是否立即试用一次改写。

---

## 本机常驻工作区（用户已装好时优先用这个）

默认路径：`D:\RenYang\writing-style-workspace\`（Windows）。不存在就建，或在别的机器上用 `--workspace` 指定。

```
writing-style-workspace/
├── samples/            偏好文章（真文风来源，ingest 落这里）
├── reports/            每次统计一个时间戳目录：20261201-2230/{metrics.md,metrics.json,style-profile.draft.md}
├── style-profile.md    当前正式档案（唯一执行依据）
├── style-profile.v1.md 历史版本（升级前先另存）
├── out/                build 产物（8 个环境）
└── drafts/             待改草稿与成稿
```

**档案只放一份在 `style-profile.md`**。改版时先 `copy style-profile.md style-profile.vN.md` 再改，不要覆盖历史。

---

## 模式 C：DROP（用户直接把文章拖进对话）

用户拖文件进来通常只说"这是我的文章，学一下"。不要问"要不要先统计"，直接按下面五步做完再汇报。

1. **收**：`python scripts/ingest.py --input <拖入的文件或目录> --dest <工作区>/samples`
   - docx / txt / md / html 都能吃；`ingest.py` 会抽正文、清零宽字符、编号落盘，并报字数。
   - 一次拖多篇就一次传多个路径；`.docx` 不用手动转文本。
2. **称**：`python scripts/analyze_style.py --input <工作区>/samples --out <工作区>/reports/<YYYYMMDD-HHmm>`
3. **比**：`python scripts/profile_diff.py --old <上一份 reports 目录> --new <新 reports 目录>`
   - 首次建档没有旧报告，跳过这步。
   - 只改判定为「高」的维度；「中」随口问一句；「无」别动。
4. **改档案**：按 diff 结果只动对应章节（映射见 `profile_diff.py` 输出），并更新 frontmatter 的 `samples` / `version` / `updated`。
5. **重装**：`python scripts/build_personal_skill.py --profile <工作区>/style-profile.md --out <工作区>/out`，然后把产物同步到用户真正在用的位置（`install.ps1 -Force` 或手动复制）。

汇报固定三段：**本次加了什么样本 / 哪些维度动了 / 要不要现在拿一篇旧文试改**。别贴整份档案，用户看不完。

不要在用户拖文件时反问"你想要什么风格" —— 样本本身就是答案。

---

## 硬性红线（两个模式都适用）

1. **技术事实零改动**：代码块、命令行、API/函数名、参数、版本号、数字、报错信息、链接、文件名 —— 一个字符都不许动。
2. **不编造**：样本里没有的信息、草稿里没有的技术点，不许为了"文风"补进去。缺信息就留 `[待补: xxx]`。
3. **文风 ≠ 改内容**：调的是句长、节奏、词汇、语气、段落切分、标题写法；不是把教程改成散文，也不是把散文改成教程。
4. **样本不足先说**：少于 3 篇或总字数少于 1500 字时，明确告诉用户"这份档案置信度低"，并只提取高置信维度。
5. **不搬原文**：改写时不许把样本里的句子原封不动搬进成稿（那是抄袭，不是学文风）。

---

## 模式 A：PROFILE 建档

### A1. 收样本

问用户要 **3~20 篇**他最满意、且**确实是他想写成的样子**的文章。支持 `.md / .txt / .docx(转文本) / 直接粘贴`。

要求用户回答三件事（一次问完，别来回拉扯）：

- 这批样本里，你最想复制的是**哪一篇**？为什么？
- 有没有**你讨厌**的风格，明确不要的？
- 目标平台/读者：技术博客（掘金/看雪/个人站）？公众号？内部文档？

把样本落盘到 `samples-private/`（已在 `.gitignore`，不随仓库上传），提示用户注意版权。

### A2. 先跑统计，再读文

```bash
python scripts/analyze_style.py --input samples-private --out style-report
```

产出 `style-report/metrics.md`（客观指标）与 `style-report/style-profile.draft.md`（带候选值的草稿）。
**不要跳过这一步**：模型对"平均句长 14 字还是 31 字"是靠猜的，脚本是称出来的。

### A3. 主观维度填充

按 `references/style-dimensions.md` 逐维核对，把草稿里的 `[待填]` 补齐。每填一维，必须能指到样本里的证据（原文短语），写进档案的"证据"栏。

参照 `templates/style-profile.template.md` 的结构。填完必须过一遍 A4 的确认话术。

### A4. 回读确认（关键，别省）

把档案浓缩成一屏，给用户确认：

> 我从你这 5 篇里读到的是：句子偏短（中位 16 字），爱用单句成段压节奏，几乎不用"值得注意的是"，转折爱说"说白了"；标题喜欢"现象 + 一句判断"，不爱用问号；举例必带自己的踩坑。有三处我拿不准：①…②…③…

用户确认后再往下走。**没确认就生成 skill = 白做。**

### A5. 生成专属 skill

```bash
python scripts/build_personal_skill.py --profile style-profile.md --name "我的技术博客文风" --out ./out
```

会按 `out/<slug>/` 输出 8 个环境的适配文件（见 README 兼容矩阵），并附带 `INSTALL.md` 说明每份文件放哪里。

### A6. 落地自检

用 `examples/before-after.md` 的方式，拿用户自己的**一篇旧文**做一次改写试跑，问一句："这像你写的吗？哪一段最不像？" 按反馈只改档案里对应的 1~2 维，**不要全量重写档案**。

---

## 模式 B：REWRITE 加工

读 `references/rewrite-protocol.md` 后按五步走，不要跳步：

1. **锁事实**：先列出草稿里所有不可动的技术要素（代码块、命令、参数、数字）。
2. **对齐结构**：用档案的结构模板重排段落顺序与层级，不增删技术信息。
3. **重铸句子**：按档案的句长分布改写——长句拆、短句并、单句成段按比例投放。
4. **换词汇与语气**：套用档案的偏好词表，规避禁用词表。
5. **调音收尾**：段落长度、开头句、结尾段、过渡句按档案收口。

完成后跑保真校验：

```bash
python scripts/verify_rewrite.py --before draft.md --after out.md
```

**校验不通过就重写那一段，不要交付。** 输出给用户时附上：
- 成稿
- 一屏"改了什么"（结构/句长/词汇/语气各一句）
- 校验结果（PASS/FAIL 与技术要素对比）

---

## 输出约定

- 成稿正文直接给 Markdown，代码块保持原语言标记。
- 不要在成稿里插入 `<!-- 文风说明 -->` 之类的注释，除非用户要。
- 一次只改一个"声部"：如果用户既要"更口语"又要"更严谨"，先问哪个优先，不要折中成一锅粥。

## 参考文件

| 文件 | 什么时候读 |
| --- | --- |
| `references/style-dimensions.md` | 建档时逐维提取（28 个维度） |
| `references/rewrite-protocol.md` | 每次改写前必读（保真红线 + 五步 + 失败模式） |
| `templates/style-profile.template.md` | 填档案时照抄结构 |
| `templates/personal-skill.template.md` | 想知道生成的专属 skill 长什么样 |
| `scripts/analyze_style.py` | 样本统计 |
| `scripts/ingest.py` | 把拖进来的 docx/txt/md/html 洗成样本 |
| `scripts/profile_diff.py` | 新样本进来后，判断哪些维度真漂移（决定要不要改档案） |
| `scripts/build_personal_skill.py` | 生成多环境产物 |
| `scripts/verify_rewrite.py` | 改写后保真校验 |
| `examples/before-after.md` | 想看一个完整改写示例 |
