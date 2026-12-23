# 内容分析

- **来源**：`api/README.md`（199 行，约 700 英文词，低于 4000 词阈值，单次翻译即可）
- **领域**：后端 API 项目文档（FastAPI + RAG + 大模型）
- **原文语气**：面向开发者的说明文档，简洁、直接，带少量推广口吻（"超级简单"式列举、结尾感叹句）
- **目标读者**：technical（开发者/工程师），常见技术术语不需要额外解释
- **目标语言**：zh-CN；模式：normal；风格：storytelling（在技术文档范围内保持流畅可读，不机械直译）

## 术语表（本次采用）

| 原文 | 译文 | 说明 |
|---|---|---|
| Embedding / embeddings | 嵌入 | 按内置词表，结合 RAG 语境统一用"嵌入" |
| RAG / Retrieval Augmented Generation | RAG / 检索增强生成 | 首次出现时给出中文并保留缩写 |
| Streaming / streamed | 流式（输出） | |
| Provider | 提供商 | |
| Embedder / Retriever / Text splitter | 嵌入模型 / 检索器 / 文本切分器 | 配置项名称，保留英文原名括注 |
| Conversation History | 对话历史 | |
| Endpoint | 端点 / 接口端点 | |
| Custom OpenAI API Endpoints | 自定义 OpenAI API 端点 | |

## 翻译难点

1. 环境变量代码块里的注释是给读者看的说明，需翻译注释但保持变量赋值、路径与 URL 原样。
2. 原文第 44 行 `OLLAMA_HOST=https://your_ollama_host"` 有多余引号，属原文笔误，译文保持原样不擅自修正。
3. 结尾 "No cloud storage is used - everything runs on your computer!" 需保留原文轻松语气，不翻成生硬说明文。
4. 保留全部 Markdown 结构：emoji 标题、`>` 引用块、多级标题、代码块与链接。
