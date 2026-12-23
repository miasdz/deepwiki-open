---
kind: external_dependency
name: 阿里云 DashScope（可选 embedding 后端）
slug: dashscope
category: external_dependency
category_hints:
    - vendor_identity
    - auth_protocol
scope:
    - '**'
source_files:
    - api/clients/dashscope.py
---

### 角色
`DashscopeClient` 通过 `DASHSCOPE_API_KEY` / `DASHSCOPE_BASE_URL` 访问 DashScope embedding 接口，可作为 OpenAI 兼容网关之外的另一种 embedding 后端。