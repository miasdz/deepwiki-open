# 翻译提示词（Normal 模式）

## 任务

将 `api/README.md` 从英文翻译为简体中文（zh-CN），受众为开发者（technical），风格为 storytelling（自然流畅、可读性强，避免翻译腔）。

## 要求

- 准确优先：所有事实、配置项、命令、路径、URL、代码逻辑与原文一致。
- 自然表达：按中文技术文档习惯组织句子，长句适当拆短，读起来像中文母语者写的。
- 保留格式：emoji 标题、引用块、多级标题、代码块、链接、加粗等 Markdown 结构全部保持。
- 代码块：命令、JSON、Python 代码原样保留；配置示例与示例代码中的英文注释翻译为中文，变量名与取值不动。
- 术语一致：Embedding → 嵌入；Provider → 提供商；RAG → RAG（检索增强生成）；Retriever → 检索器；Text splitter → 文本切分器；Endpoint → 端点。
- 受众为开发者，常见技术术语（RAG、API、JSON、token、temperature、top_p 等）不额外加注。
- 不擅自修正原文笔误（如 `OLLAMA_HOST=https://your_ollama_host"` 的多余引号）。
