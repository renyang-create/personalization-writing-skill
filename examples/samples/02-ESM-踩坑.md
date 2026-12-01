<!-- 合成样本：为演示统计脚本而人工撰写，不来自任何真实作者 -->

# 改成 ESM 之后，先报错再说

升级到 ESM 不是重构，是换一套加载规则。

先说结论：能不能改，取决于你有没有 `require` 一个 CommonJS 包。

我这边是 Node 20.11。低于 18 的版本会直接抛 `ERR_REQUIRE_ESM`，连启动都过不去。

最小的改法只有三处。

第一，`package.json` 加 `"type": "module"`。

第二，把 `__dirname` 换成 `import.meta.dirname`。

第三，所有 `require` 换成 `import`，注意 `import` 会提升到顶部。

真正的坑在第三处的顺序。`require` 是运行时求值，`import` 是静态提升，你可能在模块初始化阶段就读到一个还没赋值的变量。

报错长这样：`ReferenceError: Cannot access 'config' before initialization`。

看到这个就别怀疑 Node 了，它没抽风，是你把顺序写反了。

出口有两条。要么改成动态 `import()`，要么把初始化逻辑挪进函数里。

我选后者，因为动态 `import()` 会让打包器多切一个 chunk，冷启动反而慢 40ms 左右。

说白了，ESM 不难，难的是你项目里那些"顺手 require 一下"的地方。

顺手的东西，从来不顺手。
