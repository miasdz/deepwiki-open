---
kind: external_dependency
name: AWS Bedrock Titan Embedding（可选 embedding 后端）
slug: aws-bedrock
category: external_dependency
category_hints:
    - vendor_identity
    - auth_protocol
scope:
    - '**'
source_files:
    - api/clients/bedrock.py
    - api/config/embedder.json
---

### 角色
当 `DEEPWIKI_EMBEDDER_TYPE=bedrock` 时使用，模型 `amazon.titan-embed-text-v2:0`，dimensions=256，通过 boto3 调用对应区域端点，鉴权使用 `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_REGION`（可选 `AWS_SESSION_TOKEN` / `AWS_ROLE_ARN`）。