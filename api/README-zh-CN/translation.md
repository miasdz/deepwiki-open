# 🚀 DeepWiki API

这是 DeepWiki 的后端 API，提供智能代码分析与 AI 驱动的文档生成能力。

## ✨ 特性

- **流式 AI 响应**：基于 Google 的生成式 AI（Gemini）实时返回结果
- **智能代码分析**：自动分析 GitHub 仓库
- **RAG 实现**：通过检索增强生成（Retrieval Augmented Generation）给出贴合上下文的回答
- **本地存储**：所有数据都保存在本机——不依赖任何云端服务
- **对话历史**：在多轮提问之间保持上下文

## 🔧 快速上手

### 步骤 1：安装依赖

```bash
# 在项目根目录执行
python -m pip install poetry==2.0.1 && poetry install -C api
```

### 步骤 2：设置环境变量

在项目根目录创建一个 `.env` 文件：

```
# 必需的 API Key
GOOGLE_API_KEY=your_google_api_key        # Google Gemini 模型必需
OPENAI_API_KEY=your_openai_api_key        # 嵌入生成及 OpenAI 模型必需

# 可选的 API Key
OPENROUTER_API_KEY=your_openrouter_api_key  # 仅在使用 OpenRouter 模型时需要

# AWS Bedrock 配置
AWS_ACCESS_KEY_ID=your_aws_access_key_id      # AWS Bedrock 模型必需
AWS_SECRET_ACCESS_KEY=your_aws_secret_key     # AWS Bedrock 模型必需
AWS_REGION=us-east-1                          # 可选，默认 us-east-1
AWS_ROLE_ARN=your_aws_role_arn                # 可选，用于基于角色的身份认证

# OpenAI API 配置
OPENAI_BASE_URL=https://custom-api-endpoint.com/v1  # 可选，使用自定义 OpenAI API 端点时填写

# Ollama 主机
OLLAMA_HOST=https://your_ollama_host"  # 可选：如果 Ollama 不在本机则填写，默认 http://localhost:11434

# 服务器配置
PORT=8001  # 可选，默认 8001
```

如果你没有使用 Ollama 模式，就需要配置 OpenAI API Key 来生成嵌入；其余 API Key 只有在配置并使用对应提供商的模型时才需要。

> 💡 **这些密钥从哪里获取：**
> - 在 [Google AI Studio](https://makersuite.google.com/app/apikey) 获取 Google API Key
> - 在 [OpenAI Platform](https://platform.openai.com/api-keys) 获取 OpenAI API Key
> - 在 [OpenRouter](https://openrouter.ai/keys) 获取 OpenRouter API Key
> - 在 [AWS IAM Console](https://console.aws.amazon.com/iam/) 获取 AWS 凭证

#### 高级环境配置

##### 按提供商选择模型
DeepWiki 支持多家 LLM 提供商。你需要根据实际使用的提供商配置上面对应的环境变量：

- **Google Gemini**：需要 `GOOGLE_API_KEY`
- **OpenAI**：需要 `OPENAI_API_KEY`
- **OpenRouter**：需要 `OPENROUTER_API_KEY`
- **AWS Bedrock**：需要 `AWS_ACCESS_KEY_ID` 和 `AWS_SECRET_ACCESS_KEY`
- **Ollama**：无需 API Key（本地运行）

##### 自定义 OpenAI API 端点
`OPENAI_BASE_URL` 变量用于指定自定义的 OpenAI API 端点，适用于以下场景：

- 拥有私有 API 通道的企业用户
- 使用自托管或自行部署 LLM 服务的组织
- 接入第三方提供的、兼容 OpenAI API 的服务

**示例：** 你可以使用任意机构提供的、支持 OpenAI 协议的端点
```
OPENAI_BASE_URL=https://custom-openai-endpoint.com/v1
```

##### 配置文件
DeepWiki 现在改用 JSON 配置文件管理各个系统组件，不再把配置写死在代码里：

1. **`generator.json`**：文本生成模型配置
   - 默认位于 `api/config/`
   - 定义可用的模型提供商（Google、OpenAI、OpenRouter、AWS Bedrock、Ollama）
   - 指定每个提供商的默认模型与可用模型
   - 包含模型专属参数，如 temperature 和 top_p

2. **`embedder.json`**：嵌入模型与文本处理配置
   - 默认位于 `api/config/`
   - 定义用于向量存储的嵌入模型
   - 包含 RAG 所使用的检索器（retriever）配置
   - 指定文档分块所需的文本切分器（text splitter）设置

3. **`repo.json`**：仓库处理配置
   - 默认位于 `api/config/`
   - 包含用于排除特定文件和目录的文件过滤器
   - 定义仓库大小上限与处理规则

你还可以通过环境变量自定义配置目录的位置：

```
DEEPWIKI_CONFIG_DIR=/path/to/custom/config/dir  # 可选，指定自定义配置文件的目录
```

这样就能针对不同环境或部署场景维护不同的配置，而无需改动代码。

### 步骤 3：启动 API 服务器

```bash
# 在项目根目录执行
python -m api.main
```

API 将运行在 `http://localhost:8001`。

## 🧠 工作原理

### 1. 仓库索引
当你提供一个 GitHub 仓库 URL 时，API 会：
- 将仓库克隆到本地（如果尚未克隆）
- 读取仓库中的所有文件
- 使用 OpenAI 为这些文件生成嵌入
- 将嵌入存入本地数据库

### 2. 智能检索（RAG）
当你提出问题时：
- API 找出最相关的代码片段
- 这些片段会作为上下文提供给 AI
- AI 基于这些上下文生成回答

### 3. 实时流式输出
- 回答以流式方式实时返回
- 生成过程中就能看到答案
- 带来更具交互感的体验

## 📡 API 端点

### GET /
返回 API 的基本信息及可用端点。

### POST /chat/completions/stream
流式返回针对某个 GitHub 仓库的 AI 生成回答。

**请求体：**

```json
{
  "repo_url": "https://github.com/username/repo",
  "messages": [
    {
      "role": "user",
      "content": "What does this repository do?"
    }
  ]
}
```

**响应：**
以流式方式返回生成的文本。

## 📝 示例代码

```python
import requests

# API 端点
url = "http://localhost:8001/chat/completions/stream"

# 请求数据
payload = {
    "repo_url": "https://github.com/AsyncFuncAI/deepwiki-open",
    "messages": [
        {
            "role": "user",
            "content": "Explain how React components work"
        }
    ]
}

# 发起流式请求
response = requests.post(url, json=payload, stream=True)

# 处理流式响应
for chunk in response.iter_content(chunk_size=None):
    if chunk:
        print(chunk.decode('utf-8'), end='', flush=True)
```

## 💾 存储

所有数据都保存在你的本机：
- 克隆的仓库：`~/.adalflow/repos/`
- 嵌入与索引：`~/.adalflow/databases/`
- 生成的 Wiki 缓存：`~/.adalflow/wikicache/`

不使用任何云存储——一切都运行在你自己的电脑上！
