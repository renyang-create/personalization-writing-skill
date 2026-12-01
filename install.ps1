# ============================================================
# personalization-writing-skill 本机安装脚本（Windows / PowerShell）
#
# 做两件事：
#   1. 把 Skill 装到 CodeBuddy 的全局 skills 目录（任何对话都能触发）
#   2. 建好常驻工作区，用来存你的样本、档案、报告、产物
#
# 用法（在仓库根目录执行）：
#   .\install.ps1
#   .\install.ps1 -Workspace "E:\my-style" -Force
#   .\install.ps1 -AlsoClaude        # 顺带装到 ~/.claude/skills
# ============================================================
param(
    [string]$Workspace = "D:\RenYang\writing-style-workspace",
    [string]$SkillsRoot,
    [switch]$Force,
    [switch]$AlsoClaude
)

$ErrorActionPreference = "Stop"
$repo = $PSScriptRoot
$skillName = "personalization-writing-skill"

if (-not $SkillsRoot) { $SkillsRoot = Join-Path $env:USERPROFILE ".codebuddy\skills" }
$target = Join-Path $SkillsRoot $skillName

Write-Host "== 1/3 安装 Skill ==" -ForegroundColor Cyan
if ((Test-Path $target) -and (-not $Force)) {
    throw "目标已存在：$target`n加 -Force 覆盖。"
}
New-Item -ItemType Directory -Force -Path $target | Out-Null
foreach ($item in @("SKILL.md")) {
    Copy-Item (Join-Path $repo $item) -Destination $target -Force
}
foreach ($dir in @("references", "scripts", "templates")) {
    $dst = Join-Path $target $dir
    if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
    Copy-Item (Join-Path $repo $dir) -Destination $target -Recurse -Force
}
Write-Host "   -> $target" -ForegroundColor Green

if ($AlsoClaude) {
    $claude = Join-Path $env:USERPROFILE ".claude\skills\$skillName"
    New-Item -ItemType Directory -Force -Path $claude | Out-Null
    Copy-Item (Join-Path $repo "SKILL.md") -Destination $claude -Force
    foreach ($dir in @("references", "scripts", "templates")) {
        $dst = Join-Path $claude $dir
        if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
        Copy-Item (Join-Path $repo $dir) -Destination $claude -Recurse -Force
    }
    Write-Host "   -> $claude" -ForegroundColor Green
}

Write-Host "== 2/3 建工作区 ==" -ForegroundColor Cyan
foreach ($sub in @("samples", "reports", "out", "drafts")) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Workspace $sub) | Out-Null
}
Write-Host "   -> $Workspace" -ForegroundColor Green

Write-Host "== 3/3 写说明文件 ==" -ForegroundColor Cyan
$readme = @'
# 我的文风工作区

把喜欢的文章丢进 `samples\`，然后让 CodeBuddy 说一句「学一下我的文风」即可。

## 目录

| 目录/文件 | 放什么 |
| --- | --- |
| `samples\` | 你的偏好文章（.md / .txt / .docx 都可以，docx 会被自动转文本） |
| `reports\` | 每次统计的报告，一个时间戳一个目录（含 metrics.md / metrics.json） |
| `style-profile.md` | 当前正式文风档案（改写时唯一的依据） |
| `style-profile.v*.md` | 历史档案，改版前自动另存 |
| `out\` | 生成的多环境 skill 产物（SKILL.md / AGENTS.md / Cursor 规则 / ChatGPT 指令…） |
| `drafts\` | 待改写的草稿与改好的成稿 |

## 加样本

直接把文件拖进对话，说「这是新样本，学一下」。它会自动：

1. 洗成干净文本进 `samples\`
2. 重新统计到 `reports\<时间戳>\`
3. 和上一份报告比，只改真正漂移的那几节档案
4. 重新渲染产物到 `out\`

## 手动跑（想自己控制时）

```powershell
python __SKILL__\scripts\analyze_style.py --input samples --out reports\manual
python __SKILL__\scripts\build_personal_skill.py --profile style-profile.md --out out
```

脚本本体在 `__SKILL__`，本文档只放你的数据。
'@
$readme = $readme.Replace('__SKILL__', $target)
Set-Content -Path (Join-Path $Workspace "README.md") -Value $readme -Encoding UTF8

$profile = Join-Path $Workspace "style-profile.md"
if (-not (Test-Path $profile)) {
    Write-Host "   提示：还没有 style-profile.md，先拖几篇文章进对话建档。" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "完成。" -ForegroundColor Green
Write-Host "Skill   : $target"
Write-Host "工作区  : $Workspace"
Write-Host "下一步  : 把喜欢的文章拖进对话，说「这是新样本，学一下我的文风」。"
