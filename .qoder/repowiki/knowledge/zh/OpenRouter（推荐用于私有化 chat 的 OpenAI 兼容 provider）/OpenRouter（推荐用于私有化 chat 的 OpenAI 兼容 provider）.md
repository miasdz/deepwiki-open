---
kind: external_dependency
name: OpenRouter（推荐用于私有化 chat 的 OpenAI 兼容 provider）
slug: openrouter
category: external_dependency
category_hints:
    - vendor_identity
    - client_constraint
scope:
    - '**'
source_files:
    - api/clients/openrouter.py
---

### 角色
`openrouter` provider 的实现位于 `api/clients/openrouter.py`，读取 `OPENROUTER_BASE_URL` 并直接请求 `{base_url}/chat/completions`，任何 OpenAI 兼容网关都能用。注意：该 client **强制 `stream=False`**，一次性返回全文，首字较慢；`OPENROUTER_BASE_URL` 末尾不要带 `/`（代码直接拼接）。页面中 `generator.json` 里 `openrouter` 的 `supportsCustomModel=true`，可自定义填 `deepseek-v4` 等模型名。