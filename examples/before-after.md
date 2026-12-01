# 改写示例：AI 味草稿 → 个人文风

演示用的三个文件：

- `examples/samples/*.md` —— 三篇**合成**样本（人工按某一种文风写的，不来自任何真实作者），用来演示 `analyze_style.py` 能称出什么。
- `examples/demo/draft.md` —— 典型 AI 味草稿（"在当今快速发展的互联网时代…"）。
- `examples/demo/final.md` —— 按样本文风改写的成稿。

> 仓库里不放真实作者的文章，避免版权问题。换成你自己的样本时，把文件丢进 `samples-private/`（已被 `.gitignore` 忽略），跑同一条命令即可。

## 复现

```bash
# 1. 称文风
python scripts/analyze_style.py --input examples/samples --out style-report

# 2. 看改写前后差在哪
diff examples/demo/draft.md examples/demo/final.md      # Windows: fc examples\demo\draft.md examples\demo\final.md

# 3. 保真校验
python scripts/verify_rewrite.py --before examples/demo/draft.md --after examples/demo/final.md
```

校验输出（实测）：

```
要素              原文      成稿      丢失   结果
代码块              1       1       0   PASS
行内代码             0       0       0   PASS
URL              0       0       0   PASS
标识符             22      22       0   PASS
数字/版本            6       9       0   PASS
-------------------------------------------------------------
字数             331     291   -40
段落               8      15    +7
平均句长          31.4    18.3   -13.1
单句成段           50%     60%   +10pt

[提示·计数减少] Node 3 → 1，2.3 2 → 1（重复提及合并了，技术要素没丢）
结论: PASS —— 技术要素完整，文风改动可交付。
```

## 改了什么（对照）

| 维度 | 草稿 | 成稿 |
| --- | --- | --- |
| 开篇 | "在当今快速发展的互联网时代…"（空转铺陈 60 字） | "加缓存不会让服务变快，只会把延迟挪个地方"（结论 + 代价，24 字） |
| 标题 | "如何优化 Node 服务的响应性能"（说明书式） | "加缓存不会让服务变快，只会把延迟挪个地方"（判断式） |
| 句长 | 平均 31.4 字，最长 42 字 | 平均 18.3 字，最长 27 字 |
| 段落 | 8 段，每段 3~5 句 | 15 段，8 段是单句成段（占 60%），用于压节奏 |
| 词汇 | "值得注意的是""综上所述""首先/其次" | 全删；换成"先说结论""真正的坑在""说白了""这玩意儿" |
| 举例 | "结合业务特点""实际案例"（虚指） | "我这边是 Node 20 + Redis 7""TTL 60 秒就是容忍一分钟错价"（具体） |
| 结尾 | "综上所述…这一代价是可以接受的"（复述） | "什么时候这招会失效？当数据要求写入即可见…"（留边界） |
| 技术 | 代码块 1 个、数字 6 个、标识符 22 个 | 完全一致，代码块逐字符未变 |

## 反例：这样改就是失败

```diff
- const cache = new Map();        // 原代码
+ const cache = new Map<string, string>();   // 顺手"优化"了类型 → 违反红线 1
- P99 响应时间为 2.3 秒
+ 响应时间特别慢，大概两秒多      // 数字蒸发 → verify 会报 数字丢失
- 建议将 TTL 设置为 60 秒
+ TTL 别设太长                    // 参数消失 → 读者没法照做
```

这三条都会被 `verify_rewrite.py` 抓到，或者根本不需要它抓——红线里写得很清楚。
