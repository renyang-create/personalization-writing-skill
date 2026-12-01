# 安装 · {{NAME}}（{{SLUG}}）

档案版本 v{{VERSION}}，更新于 {{DATE}}，样本 {{SAMPLES}}，置信度 {{CONFIDENCE}}。

挑一个你正在用的环境照做，**不需要全装**。

## 1. Claude Code / CodeBuddy

```bash
# 全局（对所有项目生效）
mkdir -p ~/.claude/skills/{{SLUG}}-style && cp SKILL.md PROFILE.md ~/.claude/skills/{{SLUG}}-style/
mkdir -p ~/.codebuddy/skills/{{SLUG}}-style && cp SKILL.md PROFILE.md ~/.codebuddy/skills/{{SLUG}}-style/
```

- 项目级：放进 `<项目>/.claude/skills/{{SLUG}}-style/`（Claude Code）或 `<项目>/.codebuddy/skills/{{SLUG}}-style/`（CodeBuddy）。
- 生效验证：输入「用我的文风改这篇文章」，应答里应出现档案里的词表或句长规则。

## 2. Codex CLI / Cursor / Jules / Zed（AGENTS.md）

```bash
cp prompts/AGENTS.md <项目根>/AGENTS.md
```

已有 `AGENTS.md` 就把「存档」以上内容追加进去，别覆盖。

## 3. Cursor（Rules）

```bash
mkdir -p <项目根>/.cursor/rules
cp prompts/cursor/writing-style.mdc <项目根>/.cursor/rules/
```

全局规则：Cursor 设置 → Rules → User Rules，粘贴 `prompts/cursor/writing-style.mdc` 的正文。
`alwaysApply: false` 表示按描述触发；想强制生效就把该行改成 `alwaysApply: true`。

## 4. GitHub Copilot

```bash
mkdir -p <项目根>/.github
cp prompts/copilot-instructions.md <项目根>/.github/copilot-instructions.md
```

## 5. ChatGPT

- 自定义指令：设置 → 个性化 → 自定义指令，把 `prompts/chatgpt-instructions.md` 的「正文」段粘进去（已压到 1500 字符内）。
- 更稳：新建 Project → Instructions 粘贴正文 → Files 上传 `PROFILE.md`。

## 6. Claude 网页版 / Gemini / 豆包 / Kimi / 通义

- 新建对话，第一条消息粘 `prompts/system-prompt.md` 全文，再贴草稿。
- Gemini 可存为 Gem，系统指令粘 `prompts/system-prompt.md`。
- Claude 可存为 Project 的自定义指令（Project Knowledge 里加 `PROFILE.md`）。

## 7. 自建脚本 / API

把 `prompts/system-prompt.md` 作为 system message，草稿作为 user message。
批量改写后逐篇跑保真校验：

```bash
python <本仓库>/scripts/verify_rewrite.py --before drafts/a.md --after out/a.md
```

## 8. 只想看效果

把 `prompts/one-shot.md` 的提示词 + 一篇草稿丢给任意模型，看输出像不像你。

---

## 失效排查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 模型没按档案写 | 规则太靠后，被长上下文冲淡 | 把档案摘要放到提示词最前面 |
| 每段都一个节奏 | 档案只写了平均值，没写突变要求 | 回档案补「全文至少 2 次节奏突变」 |
| 技术细节被改 | 红线没写死 | 在提示词开头加「改动代码块即任务失败」 |
| 改出来像另一个人的风格 | 档案混了多篇风格矛盾的样本 | 回建档步骤，只保留同一风格的样本 |
