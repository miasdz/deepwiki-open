---
kind: external_dependency
name: LiteLLM 中转网关（可选 chat / embedding 后端）
slug: litellm
category: external_dependency
category_hints:
    - vendor_identity
    - framework_behavior
scope:
    - '**'
source_files:
    - api/clients/litellm.py
    - docker-compose-litellm.yml
    - litellm-config.yml
---

### 角色
仓库自带 `docker-compose-litellm.yml` 与 `litellm-config.yml`，可起一个 LiteLLM 网关后用 `litellm` provider（`LITELLM_BASE_URL`，默认 `http://localhost:4000/v1`）统一转发到任意上游模型。`LiteLLMClient` 已实现但 `embedder.json` 无内置段，需在自定义 `embedder.json` 里加 `client_class: "LiteLLMClient"`。