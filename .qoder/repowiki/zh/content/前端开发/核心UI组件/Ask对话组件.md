# Ask对话组件

<cite>
**本文档引用的文件**
- [Ask.tsx](file://src/components/Ask.tsx)
- [websocketClient.ts](file://src/utils/websocketClient.ts)
- [route.ts](file://src/app/api/chat/stream/route.ts)
- [chat.py](file://api/routers/chat.py)
- [_stream.py](file://api/chat/_stream.py)
- [codemap.py](file://api/routers/codemap.py)
- [main.py](file://api/main.py)
- [chat.py](file://api/schemas/chat.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考量](#性能考量)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)

## 简介
本文件面向“Ask对话组件”的完整技术文档，覆盖以下能力：
- 实时聊天与流式响应（WebSocket优先、HTTP SSE回退）
- 消息发送与接收流程、打字指示器与加载状态
- 上下文管理与会话历史（普通问答与深度研究模式）
- Codemap代码地图生成（阶段化事件、引用跳转）
- 错误处理与重试机制（连接失败自动降级到SSE）
- 对话配置选项（模型/提供商选择）、自定义消息格式与扩展接口
- 后端API的WebSocket连接管理与SSE流式响应的处理方式

## 项目结构
Ask组件位于前端Next.js应用中，通过WebSocket或HTTP流式接口与FastAPI后端通信。后端提供两类主要能力：
- 聊天流式完成（WebSocket / HTTP SSE）
- Codemap代码地图生成（WebSocket NDJSON / HTTP NDJSON）

```mermaid
graph TB
subgraph "前端"
A["Ask.tsx<br/>对话UI与状态管理"]
B["websocketClient.ts<br/>WS客户端封装"]
C["route.ts<br/>Next.js代理SSE"]
end
subgraph "后端(FastAPI)"
D["main.py<br/>路由注册"]
E["chat.py<br/>WS/SSE聊天端点"]
F["_stream.py<br/>多提供商流式实现"]
G["codemap.py<br/>WS/NDJSON代码地图"]
end
A --> B
A --> C
B --> E
C --> E
E --> F
D --> E
D --> G
```

**图表来源**
- [Ask.tsx:1-1428](file://src/components/Ask.tsx#L1-L1428)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)
- [route.ts:1-114](file://src/app/api/chat/stream/route.ts#L1-L114)
- [main.py:50-72](file://api/main.py#L50-L72)
- [chat.py:20-117](file://api/routers/chat.py#L20-L117)
- [_stream.py:30-406](file://api/chat/_stream.py#L30-L406)
- [codemap.py:14-69](file://api/routers/codemap.py#L14-L69)

**章节来源**
- [Ask.tsx:1-1428](file://src/components/Ask.tsx#L1-L1428)
- [main.py:50-72](file://api/main.py#L50-L72)

## 核心组件
- Ask.tsx：对话UI、消息流式渲染、深度研究与Codemap双通道、会话历史与上下文构建、下载与导航等。
- websocketClient.ts：WebSocket URL解析、聊天与Codemap的WS客户端封装、NDJSON帧缓冲解析。
- route.ts：Next.js代理SSE，将后端SSE透传到浏览器。
- chat.py：FastAPI WebSocket与SSE聊天端点，校验请求并转发给服务层。
- _stream.py：ChatStreamer抽象与各提供商实现（OpenAI、Azure、LiteLLM、Ollama、Bedrock、DashScope、Google、Anthropic）。
- codemap.py：FastAPI WS/NDJSON代码地图端点，调用服务层生成结构化步骤与引用。

**章节来源**
- [Ask.tsx:1-1428](file://src/components/Ask.tsx#L1-L1428)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)
- [route.ts:1-114](file://src/app/api/chat/stream/route.ts#L1-L114)
- [chat.py:20-117](file://api/routers/chat.py#L20-L117)
- [_stream.py:30-406](file://api/chat/_stream.py#L30-L406)
- [codemap.py:14-69](file://api/routers/codemap.py#L14-L69)

## 架构总览
Ask组件采用“WebSocket优先 + HTTP SSE回退”的双通道策略，确保在网络受限或代理环境下仍可获得流式体验。后端以FastAPI暴露WS与SSE两种传输方式，并通过统一的流式抽象适配多家LLM提供商。

```mermaid
sequenceDiagram
participant U as "用户"
participant UI as "Ask.tsx"
participant WS as "websocketClient.ts"
participant API as "FastAPI(chat.py)"
participant S as "_stream.py(各Provider)"
U->>UI : 输入问题并提交
UI->>WS : createChatWebSocket(request)
WS->>API : WS连接 /ws/chat
API->>API : 校验messages/role
API->>S : research_chat(request)
loop 流式分片
S-->>API : 文本片段
API-->>WS : send_text(chunk)
WS-->>UI : onMessage(chunk)
UI->>UI : 拼接并渲染Markdown
end
API-->>WS : close()
WS-->>UI : onClose()
UI->>UI : 提交到会话历史/进入下一轮研究
```

**图表来源**
- [Ask.tsx:804-913](file://src/components/Ask.tsx#L804-L913)
- [websocketClient.ts:64-96](file://src/utils/websocketClient.ts#L64-L96)
- [chat.py:20-67](file://api/routers/chat.py#L20-L67)
- [_stream.py:30-406](file://api/chat/_stream.py#L30-L406)

## 详细组件分析

### Ask.tsx：对话UI与流式控制
- 功能要点
  - 支持三种对话模式：快速回答、深度研究、Codemap代码地图。
  - 维护会话历史（conversationTurns），在后续提问时作为上下文发送给后端。
  - 深度研究模式下，自动迭代最多5次，基于内容启发式判断是否结束；达到上限强制收尾。
  - Codemap模式下，按阶段(analyzing/initial_codemap/diagrams)更新进度，并在有引用时自动打开右侧代码查看器。
  - 提供下载按钮，将当前响应保存为Markdown文件。
  - 当WebSocket失败时，自动切换到HTTP SSE回退路径，保证可用性。

- 关键数据流
  - 构建历史：buildHistoryFromTurns将已完成的问答对转换为消息列表，附加mode字段。
  - 提交请求：handleConfirmAsk组装ChatCompletionRequest，包含provider/model/language/token等。
  - 流式接收：onMessage累积fullResponse并实时更新UI；deepResearch分支提取阶段并维护researchStages。
  - 关闭处理：onClose根据模式决定commitTurn或继续下一轮研究。

- 错误与回退
  - onError触发fallbackToHttp，使用fetch读取ReadableStream，逐块拼接到response。
  - fallbackActiveRef避免重复提交turn或误触发完成逻辑。

```mermaid
flowchart TD
Start(["提交问题"]) --> BuildHistory["构建历史消息"]
BuildHistory --> SendWS["创建WebSocket连接"]
SendWS --> OnMsg{"收到消息?"}
OnMsg --> |是| Append["追加到fullResponse并渲染"]
Append --> DeepCheck{"深度研究?"}
DeepCheck --> |是| ExtractStage["提取阶段/更新stages"]
DeepCheck --> |否| Normal["普通模式"]
OnMsg --> |否| Close{"连接关闭?"}
Close --> |是| Decide{"模式判断"}
Decide --> |普通| Commit["提交到会话历史"]
Decide --> |深度| NextIter{"迭代计数/完成判定"}
NextIter --> |继续| Continue["continueResearch()"]
NextIter --> |结束| Finalize["最终结论/提交"]
SendWS --> Err{"连接错误?"}
Err --> |是| Fallback["HTTP SSE回退"]
Fallback --> StreamRead["读取ReadableStream"]
StreamRead --> Append
```

**图表来源**
- [Ask.tsx:257-270](file://src/components/Ask.tsx#L257-L270)
- [Ask.tsx:391-522](file://src/components/Ask.tsx#L391-L522)
- [Ask.tsx:524-617](file://src/components/Ask.tsx#L524-L617)
- [Ask.tsx:683-913](file://src/components/Ask.tsx#L683-L913)

**章节来源**
- [Ask.tsx:1-1428](file://src/components/Ask.tsx#L1-L1428)

### websocketClient.ts：WebSocket客户端与NDJSON解析
- 功能要点
  - 动态计算WS基础URL，兼容反向代理与不同端口。
  - createChatWebSocket封装聊天WS连接，统一onmessage/onerror/onclose回调。
  - createCodemapWebSocket封装NDJSON事件流，内部buffer+flush处理粘包/半包。
  - 定义Codemap数据结构（Citation/Step/Section/Data）及Phase枚举。

- 错误处理
  - onerror回调向上抛出Event对象，供上层切换回退或提示。
  - flush在onclose时尝试解析尾部残留帧，避免丢帧。

**章节来源**
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)

### route.ts：Next.js代理SSE
- 功能要点
  - POST /api/chat/stream接收前端请求，转发到后端SSE端点。
  - 使用ReadableStream管道后端响应体，设置Cache-Control:no-cache,no-transform。
  - 错误时返回JSON错误信息，保持前后端错误语义一致。

**章节来源**
- [route.ts:1-114](file://src/app/api/chat/stream/route.ts#L1-L114)

### chat.py：后端聊天WS与SSE端点
- 功能要点
  - /ws/chat：接受WS连接，校验messages与最后一条角色，循环发送流式分片。
  - /chat/completions/stream：返回StreamingResponse(text/event-stream)。
  - 捕获RepoNotIndexedError、ValueError等特定异常，返回友好错误信息。

**章节来源**
- [chat.py:20-117](file://api/routers/chat.py#L20-L117)

### _stream.py：流式抽象与多提供商实现
- 设计模式
  - ChatStreamer抽象基类，通过__init_subclass__自动注册provider映射。
  - 工厂方法create(provider, model, model_config)实例化具体实现。
- 提供商实现
  - OpenAI/Azure/LiteLLM：复用_OpenAICompatStreamer，支持chat.completions流式。
  - Ollama/OpenRouter/Bedrock/DashScope/Google/Anthropic：各自封装client调用与chunk解析。
- 输出规范
  - respond_stream返回AsyncIterator[str]，上游WS/SSE直接yield文本片段。

```mermaid
classDiagram
class ChatStreamer {
+provider : string
+respond_stream(prompt) AsyncIterator~string~
+create(provider, model, model_config) ChatStreamer
}
class OpenAIChatStreamer
class AzureChatStreamer
class LiteLLMChatStreamer
class OllamaChatStreamer
class OpenRouterChatStreamer
class BedrockChatStreamer
class DashScopeChatStreamer
class GoogleGenerativeChatStreamer
class AnthropicChatStreamer
ChatStreamer <|-- OpenAIChatStreamer
ChatStreamer <|-- AzureChatStreamer
ChatStreamer <|-- LiteLLMChatStreamer
ChatStreamer <|-- OllamaChatStreamer
ChatStreamer <|-- OpenRouterChatStreamer
ChatStreamer <|-- BedrockChatStreamer
ChatStreamer <|-- DashScopeChatStreamer
ChatStreamer <|-- GoogleGenerativeChatStreamer
ChatStreamer <|-- AnthropicChatStreamer
```

**图表来源**
- [_stream.py:30-406](file://api/chat/_stream.py#L30-L406)

**章节来源**
- [_stream.py:30-406](file://api/chat/_stream.py#L30-L406)

### codemap.py：代码地图WS/NDJSON端点
- 功能要点
  - /ws/codemap：接收WS请求，循环发送NDJSON事件（phase/codemap/error/done）。
  - /codemap/stream：HTTP回退，返回application/x-ndjson流。
  - /codemap/file：读取仓库文件内容，用于代码查看器展示。

**章节来源**
- [codemap.py:14-69](file://api/routers/codemap.py#L14-L69)

## 依赖关系分析
- 前端依赖
  - Ask.tsx依赖websocketClient.ts进行WS通信，依赖route.ts进行SSE回退。
  - Ask.tsx通过ModelSelectionModal与LanguageContext获取模型与语言配置。
- 后端依赖
  - main.py注册所有router模块，包括chat与codemap。
  - chat.py依赖schemas.chat.ChatCompletionRequest进行请求校验。
  - chat.py调用services.research.research_chat，后者再委托_stream.py的ChatStreamer。

```mermaid
graph LR
Ask["Ask.tsx"] --> WS["websocketClient.ts"]
Ask --> SSE["route.ts"]
WS --> ChatWS["chat.py(/ws/chat)"]
SSE --> ChatSSE["chat.py(/chat/completions/stream)"]
ChatWS --> Streamer["_stream.py(ChatStreamer)"]
ChatSSE --> Streamer
Main["main.py"] --> ChatWS
Main --> Codemap["codemap.py"]
```

**图表来源**
- [Ask.tsx:1-1428](file://src/components/Ask.tsx#L1-L1428)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)
- [route.ts:1-114](file://src/app/api/chat/stream/route.ts#L1-L114)
- [main.py:50-72](file://api/main.py#L50-L72)
- [chat.py:20-117](file://api/routers/chat.py#L20-L117)
- [_stream.py:30-406](file://api/chat/_stream.py#L30-L406)
- [codemap.py:14-69](file://api/routers/codemap.py#L14-L69)

**章节来源**
- [main.py:50-72](file://api/main.py#L50-L72)
- [chat.py:20-117](file://api/routers/chat.py#L20-L117)

## 性能考量
- 流式传输
  - WebSocket优先减少握手开销，适合长连接与频繁分片。
  - SSE回退利用ReadableStream管道，避免内存堆积。
- 前端渲染
  - 仅追加文本片段，避免全量重绘；Markdown按需渲染。
  - 滚动锚点保持在最新内容，提升交互流畅度。
- 后端流式
  - ChatStreamer按chunk yield，降低首字节延迟。
  - 错误分类与快速失败，避免无效I/O。

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
- WebSocket连接失败
  - 现象：onError触发，UI显示“Falling back to HTTP...”。
  - 处理：自动切换到HTTP SSE回退；检查NEXT_PUBLIC_WS_BASE_URL/NEXT_PUBLIC_API_PORT环境变量。
- 后端SSE不可用
  - 现象：route.ts中backendResponse.ok为false。
  - 处理：检查SERVER_BASE_URL与后端/chat/completions/stream可达性；查看错误头与状态码。
- 嵌入不一致/未索引
  - 现象：后端抛出RepoNotIndexedError或ValueError（嵌入尺寸不一致）。
  - 处理：重新索引仓库或修复嵌入一致性；前端显示友好错误信息。
- Codemap事件解析失败
  - 现象：NDJSON帧解析异常。
  - 处理：检查服务端事件格式；websocketClient.ts的flush会忽略尾部不完整帧。

**章节来源**
- [Ask.tsx:486-522](file://src/components/Ask.tsx#L486-L522)
- [route.ts:30-42](file://src/app/api/chat/stream/route.ts#L30-L42)
- [chat.py:41-67](file://api/routers/chat.py#L41-L67)
- [websocketClient.ts:180-202](file://src/utils/websocketClient.ts#L180-L202)

## 结论
Ask对话组件通过WebSocket优先、SSE回退的双通道设计，结合多提供商流式抽象，实现了高可用、低延迟的实时对话体验。其会话历史与深度研究迭代机制增强了上下文连贯性，Codemap模式则提供了可追溯的代码级解释。整体架构清晰、扩展性强，便于集成新的LLM提供商与业务场景。