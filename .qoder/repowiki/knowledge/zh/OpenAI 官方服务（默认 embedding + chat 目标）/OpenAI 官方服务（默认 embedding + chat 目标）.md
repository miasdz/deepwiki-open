---
kind: external_dependency
name: OpenAI 官方服务（默认 embedding + chat 目标）
slug: openai
category: external_dependency
category_hints:
    - vendor_identity
    - sdk_real_api
    - client_constraint
scope:
    - '**'
source_files:
    - api/config/embedder.json
    - api/chat/_stream.py
    - api/config.py
---

### 角色
- 默认 `DEEPWIKI_EMBEDDER_TYPE=openai` 时，向量化走 `https://api.openai.com/v1/embeddings`（`text-embedding-3-small`, dimensions=256, batch_size=500）。
- 对话侧 `provider=openai` 通过 adalflow 的 `OpenAIClient` 发起请求；该 client 硬编码 `base_url="https://api.openai.com/v1/"`，**不读取 `OPENAI_BASE_URL`**，因此私有化环境必须改用 `openrouter` / `litellm` provider 或改 `_stream.py` 传 `base_url`。

### 集成点

### 稳定用法要点
- 私有化嵌入需通过 `embedder.initialize_kwargs.base_url` 透传（`api/config.py` 会原样传给 client 构造函数）；仅设 `OPENAI_BASE_URL` 无效。
- 私有化对话优先用 `openrouter` provider（读 `OPENROUTER_BASE_URL`，拼 `{base_url}/chat/completions`，末尾不要带 `/`），或改 `_stream.py` 方案 B。
- 验证网关能力可用三组 curl 分别探测 `/v1/models`、`/v1/chat/completions`、`/v1/responses`。