# personalization-writing-skill

> 把你喜欢的文章喂进去，长出一份**你自己的文风规格书**，再用它把 AI 写出来的技术博客改成你的腔调。

不是"通用去 AI 味"，也不是"套一个人类文风模板"。这个仓库干三件事：

1. **称重**：从你的样本里量出句长、段长、单句成段比例、标点习惯、人称分布、高频口头禅。
2. **立档**：把这些数字 + 主观维度写成一份可执行的 `style-profile.md`（文风档案）。
3. **执行**：用档案改写技术博客，改完再用脚本核对**技术要素一个没丢**。

```
你的偏好文章(3~20 篇) ──► analyze_style.py ──► metrics.md（客观指标）
                              │
                              ▼
                     style-profile.md（个人文风档案，你确认）
                              │
        ┌─────────────────────┴─────────────────────┐
        ▼                                           ▼
build_personal_skill.py                     AI 草稿 + 档案 → 改写
        │                                           │
        ▼                                           ▼
  8 个环境的适配文件                        verify_rewrite.py 保真校验
```

---

## 30 秒上手

不需要装任何依赖，Python 3.9+ 即可（只用标准库）。

### 一键装到本机（Windows，推荐）

```powershell
cd D:\RenYang\repository\personalization-writing-skill; .\install.ps1 -Force
```
> 把 Skill 装到 `%USERPROFILE%\.codebuddy\skills\personalization-writing-skill\`（任何对话都能触发），并建好常驻工作区 `D:\RenYang\writing-style-workspace\`：`samples\` 存样本、`reports\` 存统计、`out\` 存产物、`drafts\` 放草稿。装完之后不用再 cd 到仓库，直接拖文章进对话即可。想换个盘就加 `-Workspace "E:\my-style"`。

### 手动走一遍

```powershell
git clone https://github.com/renyang-create/personalization-writing-skill.git; cd personalization-writing-skill
```
> 把仓库拷到本地并进入目录；`;` 在 PowerShell 里表示"前一条执行完接着执行后一条"。

```powershell
mkdir samples-private; Copy-Item examples\samples\*.md samples-private\
```
> 建一个本地样本目录，先把演示用的合成样本拷进去试跑；换成你自己的文章时，直接往 `samples-private\` 里丢 `.md` / `.txt` 即可（该目录已被 `.gitignore` 忽略，不会上传）。

```powershell
python scripts/analyze_style.py --input samples-private --out style-report
```
> 称文风：`--input` 是样本文件或目录（可写多个），`--out` 是报告输出目录。跑完看 `style-report\metrics.md`。

```powershell
Copy-Item style-report\style-profile.draft.md style-profile.md; notepad style-profile.md
```
> 把脚本生成的草稿另存成正式档案，然后用记事本打开，把里面的 `[待填]` 按 `references\style-dimensions.md` 逐条补完。

```powershell
python scripts/build_personal_skill.py --profile style-profile.md --out out
```
> 渲染多环境产物到 `out\<slug>\`，共 9 个文件；每个文件放哪、怎么生效，看生成的 `out\<slug>\INSTALL.md`。

```powershell
python scripts/verify_rewrite.py --before examples\demo\draft.md --after examples\demo\final.md
```
> 保真校验：`--before` 原稿、`--after` 成稿，按顺序配对。退出码 0 = 通过，1 = 有技术要素丢失。改写后必跑。

---

## 它到底改了些什么

拿 `examples/demo/draft.md`（典型 AI 味）→ `examples/demo/final.md` 举例：

| 维度 | 改前 | 改后 |
| --- | --- | --- |
| 开篇 | "在当今快速发展的互联网时代…" | "加缓存不会让服务变快，只会把延迟挪个地方" |
| 句长 | 平均 31.4 字 | 平均 18.3 字 |
| 段落 | 8 段，每段 3~5 句 | 15 段，8 段单句成段压节奏 |
| 词汇 | 值得注意的是 / 综上所述 | 先说结论 / 真正的坑在 / 说白了 |
| 技术 | 代码块 1、数字 6、标识符 22 | **完全一致**（脚本核对 PASS） |

完整对照见 [`examples/before-after.md`](examples/before-after.md)。

---

## 兼容哪些环境

同一份档案，渲染成各环境认的格式。主产物是 `SKILL.md`（Agent Skills 规范），其余是适配层。

| 环境 | 用哪个文件 | 放哪 |
| --- | --- | --- |
| Claude Code | `SKILL.md` | `~/.claude/skills/<slug>-style/` 或 `<项目>/.claude/skills/…` |
| CodeBuddy | `SKILL.md` | `~/.codebuddy/skills/<slug>-style/` 或 `<项目>/.codebuddy/skills/…` |
| Codex CLI / Jules / Amp / Zed | `prompts/AGENTS.md` | 项目根 `AGENTS.md` |
| Cursor | `prompts/cursor/writing-style.mdc` | `<项目>/.cursor/rules/` |
| GitHub Copilot | `prompts/copilot-instructions.md` | `<项目>/.github/copilot-instructions.md` |
| ChatGPT | `prompts/chatgpt-instructions.md` | 自定义指令 / Project Instructions（已压到 1500 字符内） |
| Claude 网页版 / Gemini / 豆包 / Kimi / 通义 | `prompts/system-prompt.md` | 作为首条消息或系统指令 / Gem |
| 自建脚本、API 批处理 | `prompts/system-prompt.md` + `prompts/one-shot.md` | system message |

不绑定任何模型厂商：不发网络请求、不内置 API Key、样本不出本机。

---

## 仓库结构

```
personalization-writing-skill/
├── SKILL.md                     Skill 主文件（Agent Skills 规范，跨 agent 复用）
├── install.ps1                  一键装到本机 + 建工作区
├── references/
│   ├── style-dimensions.md      28 个文风维度：看什么 / 取什么证据 / 怎么落成规则
│   └── rewrite-protocol.md      改写协议：保真红线 + 五步 + 12 项失败模式
├── templates/
│   ├── style-profile.template.md   文风档案模板（填完即用）
│   ├── personal-skill.template.md  生成的专属 SKILL.md 长什么样
│   └── env/                        各环境适配模板（system prompt / mdc / AGENTS / ChatGPT …）
├── scripts/
│   ├── ingest.py                docx/txt/md/html → 干净样本
│   ├── analyze_style.py         文风指纹统计（纯标准库）
│   ├── profile_diff.py          新旧指标对比，判断该改档案哪几节
│   ├── build_personal_skill.py  档案 → 多环境产物
│   └── verify_rewrite.py        改写保真校验（防技术细节被改坏）
├── examples/
│   ├── samples/                 3 篇合成样本（演示用，非真实作者）
│   ├── demo/draft.md | final.md 改写前后对照
│   └── before-after.md
└── docs/prior-art.md            开源调研：抄了什么、没抄什么、踩过什么坑
```

装到本机后，日常数据在另一个目录（不随仓库走）：

```
D:\RenYang\writing-style-workspace\
├── samples\           你的偏好文章
├── reports\           每次统计（时间戳目录，含 metrics.md / metrics.json）
├── style-profile.md   当前正式档案
├── style-profile.v*.md 历史版本
├── out\               渲染产物（8 个环境）
└── drafts\            草稿与成稿
```

---

## 五个脚本

### `ingest.py` — 收样本

```powershell
python scripts/ingest.py --input "拖进来的文章.docx" --dest samples
```
> 把 `.docx / .txt / .md / .html` 抽成干净文本落进样本目录：`--input` 收文件或目录（可多个），`--dest` 是样本目录，`--tag` 记来源，`--dry-run` 只看不写。会清零宽字符、压多余空行、按序号编号，并提示样本量够不够（<3 篇或 <1500 字会警告置信度低）。

### `profile_diff.py` — 判断该不该改档案

```powershell
python scripts/profile_diff.py --old reports\2026-11-01 --new reports\2026-12-01
```
> 拿新旧两份 `metrics.json` 对比，输出每个维度的旧值/新值/变化，并判定「高（该改档案）/ 中（可选）/ 无（别动）」，最后告诉你改哪一节。`--strict` 有高级漂移时退出码 1。**升级档案只改这些节，别全量重写。**

### `analyze_style.py` — 称文风

```powershell
python scripts/analyze_style.py --input 目录或文件... --out style-report --top 25
```
> `--top` 控制高频字串的返回数量（默认 25）。输出 `metrics.md`（客观指标）和 `style-profile.draft.md`（带 `[待填]` 的草稿）。

会算：句长中位/P25/P90/分桶、段长与单句成段比例、标点每千字密度、人称分布、过渡词每千字、标题写法统计、代码块与列表密度、跨文档复现的高频字串。

### `build_personal_skill.py` — 生成专属 skill

```powershell
python scripts/build_personal_skill.py --profile style-profile.md --name "我的文风" --slug my-style --out out
```
> 档案里还有 `[待填]` 会直接报错（退出码 3）；只想预览渲染效果就加 `--allow-incomplete`。

### `verify_rewrite.py` — 保真校验

```powershell
python scripts/verify_rewrite.py --before draft.md --after out.md --quiet
```
> 比对代码块、行内代码、URL、标识符、数字/版本号。代码块/行内代码/URL 要求**逐字一致**；标识符与数字只要求**不丢失**（正文里重复次数变少会给出提示，不算失败）。

---

## 两条硬规矩

1. **技术零改动**：代码块、命令行、函数名、参数、版本号、数字、报错、链接 —— 一个字符都不改。这条由 `verify_rewrite.py` 机器兜底。
2. **不编造**：档案里没有、草稿里没有的技术信息，不许为了"文风"加进去。缺了就写 `[待补: xxx]`。

文风是默认值，不是法条：当"极短句"遇上连续推导、当"不用列表"遇上并列步骤，优先技术正确与读者可用。

---

## 样本与版权

- 真实样本请放 `samples-private/`，该目录与 `out/`、`style-report/` 都在 `.gitignore` 里。
- 仓库自带的 `examples/samples/` 是**合成样本**，为演示脚本而人工撰写，不代表任何真实作者。
- 学文风是学句法、节奏、词汇偏好，**不是搬句子**。档案里的「证据摘录」只用于校准，改写时禁止照搬。

---

## 设计取舍

为什么不做通用文风模板、为什么不套现成的 AI 痕迹清单、抄了开源项目哪些做法 —— 见 [`docs/prior-art.md`](docs/prior-art.md)。

一句话概括差异：

> 别人让 AI 写得更像人，这个仓库让 AI 写得更像**你**。

## License

MIT
