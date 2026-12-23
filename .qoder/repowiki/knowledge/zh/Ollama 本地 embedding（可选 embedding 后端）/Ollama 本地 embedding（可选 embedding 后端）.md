---
kind: external_dependency
name: Ollama 本地 embedding（可选 embedding 后端）
slug: ollama
category: external_dependency
category_hints:
    - vendor_identity
    - client_constraint
scope:
    - '**'
source_files:
    - api/clients/ollama.py
    - api/config/embedder.json
---

### 角色
当 `DEEPWIKI_EMBEDDER_TYPE=ollama` 时使用，模型为 `nomic-embed-text`，请求 `OLLAMA_HOST`（默认 `http://localhost:11434`）的 `/api/embed`；本项目对 adalflow 的 OllamaClient 做了批量 `embed` API patch。