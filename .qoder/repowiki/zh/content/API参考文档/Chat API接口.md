# Chat API接口

<cite>
**本文档引用的文件**
- [api/main.py](file://api/main.py)
- [api/routers/chat.py](file://api/routers/chat.py)
- [api/schemas/chat.py](file://api/schemas/chat.py)
- [api/schemas/base.py](file://api/schemas/base.py)
- [api/services/research.py](file://api/services/research.py)
- [api/chat/_stream.py](file://api/chat/_stream.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与优化](#性能与优化)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本文件为 Chat API 接口的完整技术文档，覆盖以下能力：
- RESTful 流式响应端点（SSE）与 WebSocket 聊天端点
- 会话管理、消息发送、上下文保持
- 多轮对话与“深度研究”模式
- RAG 检索增强与上下文窗口控制
- 模型提供商集成（OpenAI、Azure、LiteLLM、Ollama、OpenRouter、Bedrock、DashScope、Google、Anthropic）
- 错误处理策略、连接管理与恢复建议
- 前端对接示例与最佳实践

## 项目结构
后端基于 FastAPI，路由集中在 routers/chat.py，请求体在 schemas/chat.py 与 base.py，业务逻辑在 services/research.py，模型流式适配在 chat/_stream.py。应用入口在 main.py。

```mermaid
graph TB
A["FastAPI 应用<br/>api/main.py"] --> B["路由模块<br/>api/routers/chat.py"]
B --> C["请求校验/数据模型<br/>api/schemas/chat.py, api/schemas/base.py"]
B --> D["业务编排<br/>api/services/research.py"]
D --> E["RAG 检索缓存/准备<br/>api/services/research.py"]
D --> F["Prompt 构建与历史拼接<br/>api/services/research.py"]
D --> G["模型流式适配器注册表<br/>api/chat/_stream.py"]
G --> H["各提供商客户端封装"]
```

图表来源
- [api/main.py:50-72](file://api/main.py#L50-L72)
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/schemas/chat.py:1-26](file://api/schemas/chat.py#L1-L26)
- [api/schemas/base.py:1-45](file://api/schemas/base.py#L1-L45)
- [api/services/research.py:1-311](file://api/services/research.py#L1-L311)
- [api/chat/_stream.py:1-406](file://api/chat/_stream.py#L1-L406)

章节来源
- [api/main.py:50-72](file://api/main.py#L50-L72)

## 核心组件
- 路由层
  - WebSocket /ws/chat：接收 JSON 请求，逐块转发模型输出
  - POST /chat/completions/stream：返回 SSE 流式响应
- 数据模型
  - ChatMessage：role/content/mode
  - ChatCompletionRequest：继承 RepoRequestBase，包含 messages、research_iteration
  - RepoRequestBase：repo_url/type/token/provider/model/language/过滤参数等
- 业务层
  - research_chat：组装系统提示、对话历史、RAG 上下文，选择模型流式器并产出 AsyncIterator[str]
- 模型适配层
  - ChatStreamer 抽象基类 + 多个 provider 实现（OpenAI/Azure/LiteLLM/Ollama/OpenRouter/Bedrock/DashScope/Google/Anthropic）

章节来源
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/schemas/chat.py:1-26](file://api/schemas/chat.py#L1-L26)
- [api/schemas/base.py:1-45](file://api/schemas/base.py#L1-L45)
- [api/services/research.py:1-311](file://api/services/research.py#L1-L311)
- [api/chat/_stream.py:1-406](file://api/chat/_stream.py#L1-L406)

## 架构总览
整体流程：客户端通过 HTTP(SSE) 或 WebSocket 发起聊天请求；服务端校验请求后调用 research_chat，内部完成 RAG 检索、上下文拼装、模型选择与流式生成，最终将文本块以事件流或 WebSocket 帧形式返回。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "FastAPI 路由<br/>routers/chat.py"
participant Service as "业务服务<br/>services/research.py"
participant Streamer as "模型流式器<br/>chat/_stream.py"
participant Provider as "外部模型API"
Client->>Router : POST /chat/completions/stream (JSON)
Router->>Service : research_chat(request)
Service->>Service : 校验/构建历史/RAG检索/Prompt
Service->>Streamer : create(provider,model,model_config)
Streamer->>Provider : 流式请求(带temperature/top_p等)
Provider-->>Streamer : 增量token
Streamer-->>Service : yield chunk
Service-->>Router : AsyncIterator[str]
Router-->>Client : text/event-stream 分块
```

图表来源
- [api/routers/chat.py:69-117](file://api/routers/chat.py#L69-L117)
- [api/services/research.py:82-311](file://api/services/research.py#L82-L311)
- [api/chat/_stream.py:30-56](file://api/chat/_stream.py#L30-L56)

## 详细组件分析

### 路由与协议
- WebSocket /ws/chat
  - 接受 JSON 请求体，要求 messages 非空且最后一条 role=user
  - 逐块转发 research_chat 的异步迭代结果
  - 断连时关闭连接，异常时发送友好错误信息
- HTTP SSE /chat/completions/stream
  - 同样校验 messages 与最后一条 role=user
  - 返回 StreamingResponse，media_type=text/event-stream
  - 对特定异常映射为合适的 HTTP 状态码与 detail

```mermaid
flowchart TD
Start(["进入路由"]) --> CheckMsg["校验messages是否为空"]
CheckMsg --> |为空| Err400["返回400错误"]
CheckMsg --> |非空| CheckRole["校验最后一条role是否为用户"]
CheckRole --> |否| Err400
CheckRole --> |是| CallService["调用research_chat()"]
CallService --> Stream{"是否SSE?"}
Stream --> |是| ReturnSSE["返回StreamingResponse"]
Stream --> |否| WSLoop["WebSocket循环发送chunk"]
ReturnSSE --> End(["结束"])
WSLoop --> End
```

图表来源
- [api/routers/chat.py:15-67](file://api/routers/chat.py#L15-L67)
- [api/routers/chat.py:69-117](file://api/routers/chat.py#L69-L117)

章节来源
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)

### 数据模型
- ChatMessage
  - role: user/assistant
  - content: 字符串
  - mode: normal | deep_research
- ChatCompletionRequest
  - 继承 RepoRequestBase
  - messages: list[ChatMessage]
  - research_iteration: int >= 1（仅 deep_research 模式使用）
- RepoRequestBase
  - repo_url/type/token/provider/model/language
  - excluded_dirs/excluded_files/included_dirs/included_files（支持字符串换行或数组）

章节来源
- [api/schemas/chat.py:1-26](file://api/schemas/chat.py#L1-L26)
- [api/schemas/base.py:1-45](file://api/schemas/base.py#L1-L45)

### 业务编排：research_chat
- 输入校验与 token 估算
  - 若最后一条消息过长，标记 input_too_large，跳过 RAG 检索以避免超限
- RAG 准备与缓存
  - 根据 request 键值构造缓存键，复用 RAG 实例
  - 调用 prepare_repo_index 初始化 retriever，支持包含/排除目录与文件
- 对话历史与上下文
  - 从 messages 中按 user/assistant 成对拼接 conversation_history
  - 当 input_too_large 为假时执行 RAG 检索，按文件路径分组并附带行号元数据，形成 context_text
- Prompt 构建
  - 依据 mode 与 research_iteration 选择不同 system_prompt（首次/中间/最终迭代或普通对话）
  - 组合 system_prompt、query、conversation_history、context 生成 prompt
- 流式输出与回退
  - 创建 ChatStreamer 实例，优先尝试含上下文的 prompt
  - 若触发 token 限制错误，自动回退到简化 prompt（不含上下文）
  - 其他异常统一包装 error_hint 并 yield 错误片段

```mermaid
flowchart TD
S(["开始"]) --> Validate["校验messages/role"]
Validate --> TokenEst["估算tokens并判断是否过大"]
TokenEst --> |过大| SkipRAG["跳过RAG检索"]
TokenEst --> |正常| DoRAG["执行RAG检索并格式化上下文"]
SkipRAG --> BuildHistory["拼接对话历史"]
DoRAG --> BuildHistory
BuildHistory --> ChooseSystem["根据mode/iteration选择system_prompt"]
ChooseSystem --> BuildPrompt["组装prompt(含history/context)"]
BuildPrompt --> CreateStreamer["创建ChatStreamer"]
CreateStreamer --> TryStream["尝试流式生成(含上下文)"]
TryStream --> |TokenLimit| Fallback["回退到简化prompt(无上下文)"]
TryStream --> |成功| YieldChunks["yield文本块"]
Fallback --> YieldChunks
YieldChunks --> E(["结束"])
```

图表来源
- [api/services/research.py:82-311](file://api/services/research.py#L82-L311)

章节来源
- [api/services/research.py:1-311](file://api/services/research.py#L1-L311)

### 模型流式适配层
- ChatStreamer 抽象基类
  - 提供 create(provider, model, model_config) 工厂方法
  - 定义 respond_stream(prompt) -> AsyncIterator[str]
- 已实现的 Provider
  - Ollama：支持 temperature/top_p/num_ctx，过滤 <think> 标签
  - OpenRouter：支持 temperature/top_k
  - _OpenAICompatStreamer：OpenAI/Azure/LiteLLM 通用实现，必要时直接调用 /chat/completions
  - Bedrock：支持 temperature/top_p
  - DashScope：支持 temperature/top_p
  - GoogleGenerative：支持 temperature/top_p/top_k
  - Anthropic：通过 Bedrock 通道，支持 max_tokens/temperature/top_p
- 错误提示
  - 每个 Provider 可设置 error_hint，便于上层统一展示

```mermaid
classDiagram
class ChatStreamer {
+provider : str
+error_hint : str
+create(provider, model, model_config) ChatStreamer
+respond_stream(prompt) AsyncIterator~str~
}
class OllamaChatStreamer
class OpenRouterChatStreamer
class _OpenAICompatStreamer {
+use_chat_completions_api : bool
+_build_client() OpenAIClient
}
class OpenAIChatStreamer
class AzureChatStreamer
class LiteLLMChatStreamer
class BedrockChatStreamer
class DashScopeChatStreamer
class GoogleGenerativeChatStreamer
class AnthropicChatStreamer
ChatStreamer <|-- OllamaChatStreamer
ChatStreamer <|-- OpenRouterChatStreamer
ChatStreamer <|-- _OpenAICompatStreamer
_OpenAICompatStreamer <|-- OpenAIChatStreamer
_OpenAICompatStreamer <|-- AzureChatStreamer
_OpenAICompatStreamer <|-- LiteLLMChatStreamer
ChatStreamer <|-- BedrockChatStreamer
ChatStreamer <|-- DashScopeChatStreamer
ChatStreamer <|-- GoogleGenerativeChatStreamer
ChatStreamer <|-- AnthropicChatStreamer
```

图表来源
- [api/chat/_stream.py:30-56](file://api/chat/_stream.py#L30-L56)
- [api/chat/_stream.py:58-99](file://api/chat/_stream.py#L58-L99)
- [api/chat/_stream.py:101-136](file://api/chat/_stream.py#L101-L136)
- [api/chat/_stream.py:138-198](file://api/chat/_stream.py#L138-L198)
- [api/chat/_stream.py:200-257](file://api/chat/_stream.py#L200-L257)
- [api/chat/_stream.py:259-297](file://api/chat/_stream.py#L259-L297)
- [api/chat/_stream.py:299-330](file://api/chat/_stream.py#L299-L330)
- [api/chat/_stream.py:332-358](file://api/chat/_stream.py#L332-L358)
- [api/chat/_stream.py:360-406](file://api/chat/_stream.py#L360-L406)

章节来源
- [api/chat/_stream.py:1-406](file://api/chat/_stream.py#L1-L406)

### 前端对接与连接示例
- SSE（推荐用于浏览器）
  - 使用 fetch 或 EventSource 订阅 /chat/completions/stream
  - 读取 response.body 的文本流，按行解析事件
- WebSocket
  - 建立 ws://host/ws/chat 连接
  - 发送 JSON 请求体（同 ChatCompletionRequest）
  - 逐条接收文本块，直到连接关闭

注意：
- 确保 CORS 允许跨域（已在 main.py 启用）
- 建议在客户端实现重试与断线重连逻辑

章节来源
- [api/main.py:56-62](file://api/main.py#L56-L62)
- [api/routers/chat.py:20-67](file://api/routers/chat.py#L20-L67)
- [api/routers/chat.py:69-117](file://api/routers/chat.py#L69-L117)

## 依赖关系分析
- 路由依赖
  - routers/chat.py 依赖 schemas/chat.py、schemas/base.py、services/research.py
- 业务依赖
  - services/research.py 依赖 chat/_stream.py（通过 ChatStreamer.create）、RAG、Repository、Prompts
- 模型适配依赖
  - chat/_stream.py 通过各 Provider 客户端封装访问外部模型 API

```mermaid
graph LR
Router["routers/chat.py"] --> Schema["schemas/chat.py, schemas/base.py"]
Router --> Service["services/research.py"]
Service --> Streamer["chat/_stream.py"]
Streamer --> Providers["各Provider客户端"]
```

图表来源
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/services/research.py:1-311](file://api/services/research.py#L1-L311)
- [api/chat/_stream.py:1-406](file://api/chat/_stream.py#L1-L406)

章节来源
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/services/research.py:1-311](file://api/services/research.py#L1-L311)
- [api/chat/_stream.py:1-406](file://api/chat/_stream.py#L1-L406)

## 性能与优化
- 上下文窗口控制
  - 对超长输入进行 token 估算，超过阈值则跳过 RAG 检索，避免超出模型上下文限制
  - 触发 token 限制错误时自动回退到不含上下文的简化 prompt
- RAG 缓存
  - 基于 repo_url/type/token/provider/model/过滤参数等构造缓存键，复用 RAG 实例，减少重复准备开销
- 流式传输
  - 使用 SSE 或 WebSocket 流式返回，降低首字节延迟
- 模型参数调优
  - 根据 provider 配置 temperature/top_p/top_k/max_tokens/num_ctx 等参数，平衡质量与速度
- 并发与资源
  - 使用异步迭代与流式 I/O，提高吞吐
  - 合理设置上游模型 API 的超时与重试策略

章节来源
- [api/services/research.py:26-311](file://api/services/research.py#L26-L311)
- [api/chat/_stream.py:138-198](file://api/chat/_stream.py#L138-L198)

## 故障排查指南
- 常见错误与处理
  - 未提供 messages 或最后一条不是 user：返回 400
  - 仓库未索引：抛出 RepoNotIndexedError，HTTP 返回 425
  - 嵌入不一致或无有效文档：返回 500 并给出具体原因
  - 所有嵌入维度不一致：返回 500 并提示重试
- 连接与网络
  - WebSocket 断连会记录日志并安全关闭
  - SSE 流式响应在异常时记录错误日志并返回 500
- 模型密钥与环境变量
  - 各 Provider 提供 error_hint，指引检查环境变量（如 OPENAI_API_KEY、AZURE_*、LITELLM_API_KEY、AWS_*、DASHSCOPE_*、GOOGLE_API_KEY 等）

章节来源
- [api/routers/chat.py:15-67](file://api/routers/chat.py#L15-L67)
- [api/routers/chat.py:69-117](file://api/routers/chat.py#L69-L117)
- [api/services/research.py:30-311](file://api/services/research.py#L30-L311)
- [api/chat/_stream.py:101-136](file://api/chat/_stream.py#L101-L136)
- [api/chat/_stream.py:200-257](file://api/chat/_stream.py#L200-L257)
- [api/chat/_stream.py:259-297](file://api/chat/_stream.py#L259-L297)
- [api/chat/_stream.py:299-330](file://api/chat/_stream.py#L299-L330)
- [api/chat/_stream.py:332-358](file://api/chat/_stream.py#L332-L358)
- [api/chat/_stream.py:360-406](file://api/chat/_stream.py#L360-L406)

## 结论
该 Chat API 提供了统一的流式聊天能力，支持多种模型提供商与灵活的上下文控制。通过 RAG 检索与对话历史拼接，可在多轮对话中保持上下文一致性；SSE 与 WebSocket 双通道满足不同场景的连接需求。结合错误处理与回退机制，提升了鲁棒性与可用性。

## 附录

### API 规范摘要
- 端点
  - POST /chat/completions/stream
    - Content-Type: application/json
    - Request: ChatCompletionRequest
    - Response: text/event-stream（分块文本）
  - WebSocket /ws/chat
    - 握手后发送 JSON 请求体（同 ChatCompletionRequest）
    - 逐条接收文本块，直至连接关闭
- 请求字段
  - repo_url/type/token/provider/model/language
  - messages: [{role,content,mode}]
  - research_iteration: int >= 1（deep_research 模式）
- 关键行为
  - 校验 messages 非空且最后一条 role=user
  - 超长输入自动跳过 RAG 并回退到简化 prompt
  - 深度研究模式按 iteration 切换 system_prompt

章节来源
- [api/routers/chat.py:69-117](file://api/routers/chat.py#L69-L117)
- [api/schemas/chat.py:1-26](file://api/schemas/chat.py#L1-L26)
- [api/schemas/base.py:1-45](file://api/schemas/base.py#L1-L45)
- [api/services/research.py:82-311](file://api/services/research.py#L82-L311)