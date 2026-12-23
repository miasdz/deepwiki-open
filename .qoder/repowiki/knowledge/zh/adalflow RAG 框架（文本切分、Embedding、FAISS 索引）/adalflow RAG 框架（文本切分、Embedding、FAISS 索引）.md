---
kind: external_dependency
name: adalflow RAG 框架（文本切分、Embedding、FAISS 索引）
slug: adalflow
category: external_dependency
category_hints:
    - framework_behavior
    - sdk_real_api
scope:
    - '**'
source_files:
    - api/rag/pipeline.py
    - api/rag/rag.py
    - api/config/embedder.json
---

### 角色

### 稳定行为要点
- `TextSplitter` 支持 `split_by` 取值 `word / sentence / page / passage / token`；只有 `token` 按 tiktoken cl100k 的 token 数切分，`word` 是按空格分隔片段数切分，中文/压缩 JS 等无空格文本在 `word` 模式下可能产生远超 8192 tokens 的单块。
- `chunk_overlap` 是滑动窗口相邻块的重复量（`step = chunk_size - chunk_overlap`），必须满足 `0 <= chunk_overlap < chunk_size`，否则启动抛 `ValueError`；一般取 `chunk_size` 的 10%~20%。
- embedding 结果落盘 `~/.adalflow/databases/{repo}.pkl`；`prepare_db_index` 发现已有 `.pkl` 即直接加载，不会重新切分，因此改切分策略后必须删除旧索引再重建。