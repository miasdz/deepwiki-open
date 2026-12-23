# API路由层

<cite>
**本文引用的文件**
- [api/main.py](file://api/main.py)
- [api/routers/auth.py](file://api/routers/auth.py)
- [api/routers/chat.py](file://api/routers/chat.py)
- [api/routers/codemap.py](file://api/routers/codemap.py)
- [api/routers/repo.py](file://api/routers/repo.py)
- [api/routers/system.py](file://api/routers/system.py)
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/schemas/auth.py](file://api/schemas/auth.py)
- [api/schemas/chat.py](file://api/schemas/chat.py)
- [api/schemas/codemap.py](file://api/schemas/codemap.py)
- [api/schemas/repo.py](file://api/schemas/repo.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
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
10. [附录：API调用示例与最佳实践](#附录api调用示例与最佳实践)

## 简介
本文件聚焦 DeepWiki-Open 的 FastAPI 路由层，系统性讲解路由组织、请求处理流程、响应格式化机制，以及各路由模块的职责边界。重点覆盖：
- 认证路由(auth)：鉴权开关与校验
- 聊天路由(chat)：WebSocket 与 SSE 流式对话
- 代码地图路由(codemap)：NDJSON 事件流与文件读取
- 仓库路由(repo)：索引预热与心跳保活
- 系统路由(system)：健康检查与模型配置
- Wiki路由(wiki)：任务提交、状态查询、SSE 进度流与导出

## 项目结构
FastAPI 应用入口在 api/main.py，集中完成：
- 环境变量加载与日志初始化
- CORS 中间件注册
- 路由模块统一挂载
- 根路径动态列出可用端点

```mermaid
graph TB
A["FastAPI 应用<br/>api/main.py"] --> B["CORS 中间件"]
A --> C["路由: system"]
A --> D["路由: auth"]
A --> E["路由: repo"]
A --> F["路由: wiki"]
A --> G["路由: chat"]
A --> H["路由: codemap"]
```

**图表来源**
- [api/main.py:50-72](file://api/main.py#L50-L72)

**章节来源**
- [api/main.py:1-119](file://api/main.py#L1-L119)

## 核心组件
- 路由组织：每个功能域一个 router 模块，通过 app.include_router 挂载，统一前缀或标签便于文档分组。
- 参数验证：使用 Pydantic 模型进行入参校验与类型约束，如 ChatCompletionRequest、CodeMapRequest、RepoPrepareRequest、WikiTaskRequest 等。
- 错误处理：HTTPException 与 WebSocket 异常分支结合，保证前端可感知错误并优雅降级。
- 流式响应：SSE（text/event-stream）用于长时任务进度；WebSocket 用于实时双向通信；NDJSON 用于结构化事件流。

**章节来源**
- [api/routers/auth.py:1-23](file://api/routers/auth.py#L1-L23)
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [api/routers/repo.py:1-79](file://api/routers/repo.py#L1-L79)
- [api/routers/system.py:1-87](file://api/routers/system.py#L1-L87)
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/schemas/chat.py:1-26](file://api/schemas/chat.py#L1-L26)
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)
- [api/schemas/repo.py:1-60](file://api/schemas/repo.py#L1-L60)
- [api/schemas/wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)

## 架构总览
整体数据流遵循“路由 -> 服务/工具 -> 外部依赖”的分层模式：
- 路由层负责协议适配（HTTP/WebSocket/SSE）、参数校验、错误映射、响应封装。
- 服务层负责业务编排（RAG检索、索引构建、Wiki生成、代码地图生成）。
- 外部依赖包括嵌入模型、LLM提供商、文件系统缓存、Git仓库等。

```mermaid
graph TB
subgraph "客户端"
FE["前端/调用方"]
end
subgraph "API 网关"
FASTAPI["FastAPI 应用<br/>main.py"]
CORS["CORS 中间件"]
end
subgraph "路由层"
R_AUTH["auth 路由"]
R_CHAT["chat 路由"]
R_CODEMAP["codemap 路由"]
R_REPO["repo 路由"]
R_SYSTEM["system 路由"]
R_WIKI["wiki 路由"]
end
subgraph "服务层"
S_RESEARCH["research 服务"]
S_CODERMAP["codemap 服务"]
S_WIKI["wiki 服务"]
S_RAG["rag 索引"]
S_REPO["repository 仓库"]
end
subgraph "外部依赖"
LLM["大模型/嵌入模型"]
FS["本地缓存/文件系统"]
GIT["Git 仓库"]
end
FE --> FASTAPI
FASTAPI --> CORS
FASTAPI --> R_AUTH
FASTAPI --> R_CHAT
FASTAPI --> R_CODEMAP
FASTAPI --> R_REPO
FASTAPI --> R_SYSTEM
FASTAPI --> R_WIKI
R_CHAT --> S_RESEARCH
R_CODEMAP --> S_CODERMAP
R_REPO --> S_RAG
R_REPO --> S_REPO
R_WIKI --> S_WIKI
S_RESEARCH --> LLM
S_CODERMAP --> LLM
S_WIKI --> LLM
S_RAG --> FS
S_REPO --> GIT
```

[此图为概念性架构图，不直接映射具体源码文件]

## 详细组件分析

### 认证路由(auth)
- 职责：提供鉴权开关查询与授权码校验接口。
- 关键点：
  - GET /auth/status：返回是否启用鉴权。
  - POST /auth/validate：校验授权码是否与配置一致。
- 参数验证：AuthorizationConfig(code)。
- 错误处理：无显式异常抛出，成功与否由布尔结果表达。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "auth 路由"
participant Config as "配置(WIKI_AUTH_*)"
Client->>Router : GET /auth/status
Router->>Config : 读取 WIKI_AUTH_MODE
Config-->>Router : 布尔值
Router-->>Client : {"auth_required" : bool}
Client->>Router : POST /auth/validate {code}
Router->>Config : 读取 WIKI_AUTH_CODE
Config-->>Router : 期望码
Router-->>Client : {"success" : bool}
```

**图表来源**
- [api/routers/auth.py:9-22](file://api/routers/auth.py#L9-L22)
- [api/schemas/auth.py:1-6](file://api/schemas/auth.py#L1-L6)

**章节来源**
- [api/routers/auth.py:1-23](file://api/routers/auth.py#L1-L23)
- [api/schemas/auth.py:1-6](file://api/schemas/auth.py#L1-L6)

### 聊天路由(chat)
- 职责：提供两种流式对话能力——WebSocket 与 HTTP SSE。
- 关键点：
  - WebSocket /ws/chat：接收 JSON 消息，校验最后一条必须为用户消息，逐块转发 research_chat 生成的片段。
  - HTTP POST /chat/completions/stream：返回 text/event-stream，内部同样调用 research_chat。
- 参数验证：ChatCompletionRequest(messages, research_iteration)，role 与 mode 约束。
- 错误处理：区分 RepoNotIndexedError、ValueError（嵌入不一致等），返回不同状态码与提示。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant WS as "WebSocket 路由"
participant Service as "research_chat"
participant LLM as "大模型/嵌入"
Client->>WS : 连接 /ws/chat
WS->>WS : 接收 JSON 并校验 messages/role
WS->>Service : research_chat(request)
loop 流式分片
Service-->>WS : chunk
WS-->>Client : send_text(chunk)
end
WS-->>Client : close()
```

**图表来源**
- [api/routers/chat.py:20-67](file://api/routers/chat.py#L20-L67)
- [api/schemas/chat.py:1-26](file://api/schemas/chat.py#L1-L26)

**章节来源**
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/schemas/chat.py:1-26](file://api/schemas/chat.py#L1-L26)

### 代码地图路由(codemap)
- 职责：为仓库问题生成结构化代码地图，支持 WebSocket 与 HTTP NDJSON 流。
- 关键点：
  - WebSocket /ws/codemap：逐条发送 NDJSON 事件，包含步骤、引用、摘要等。
  - HTTP POST /codemap/stream：以 application/x-ndjson 返回事件流。
  - GET /codemap/file：按仓库URL/类型与相对路径读取文件内容。
- 参数验证：CodeMapRequest(question, repo_url/type 等继承自 RepoRequestBase)。
- 错误处理：捕获异常并回传 type="error" 的事件或 HTTP 500。

```mermaid
flowchart TD
Start(["进入 /codemap/stream"]) --> Validate["校验 CodeMapRequest"]
Validate --> Stream["generate_codemap(request) 迭代事件"]
Stream --> Send{"连接有效?"}
Send --> |是| Write["写入 NDJSON 事件"]
Send --> |否| End(["结束"])
Write --> Stream
```

**图表来源**
- [api/routers/codemap.py:39-49](file://api/routers/codemap.py#L39-L49)
- [api/schemas/codemap.py:59-63](file://api/schemas/codemap.py#L59-L63)

**章节来源**
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

### 仓库路由(repo)
- 职责：仓库索引预热与就绪探测，保障后续 RAG 检索可用。
- 关键点：
  - POST /repo/prepare：若已存在索引则快速返回 ready/done；否则启动异步任务并周期性发送 progress 心跳，直到 done/error。
  - GET /repo/index/status：轻量探针，判断索引是否存在。
- 心跳策略：每 10s 发送一次 progress，避免代理超时中断长连接。
- 错误处理：任务异常时发送 error 事件并记录日志。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "repo 路由"
participant Index as "prepare_index(异步)"
participant Cache as "repo_index_exist"
Client->>Router : POST /repo/prepare {repo_url,type}
Router->>Cache : 检查索引是否存在
alt 已存在
Cache-->>Router : true
Router-->>Client : event : ready + event : done
else 不存在
Cache-->>Router : false
Router->>Index : 创建异步任务
loop 每10秒
Router-->>Client : event : progress {elapsed_sec}
end
Index-->>Router : 完成/异常
Router-->>Client : event : done 或 event : error
end
```

**图表来源**
- [api/routers/repo.py:23-66](file://api/routers/repo.py#L23-L66)
- [api/schemas/repo.py:7-10](file://api/schemas/repo.py#L7-L10)

**章节来源**
- [api/routers/repo.py:1-79](file://api/routers/repo.py#L1-L79)
- [api/schemas/repo.py:1-60](file://api/schemas/repo.py#L1-L60)

### 系统路由(system)
- 职责：健康检查、语言配置、模型配置。
- 关键点：
  - GET /health：返回服务健康状态与时间戳。
  - GET /lang/config：返回语言配置。
  - GET /models/config：聚合 providers 与 models，失败时返回默认配置以保证可用性。
- 错误处理：模型配置获取失败时降级到默认 Google 配置。

```mermaid
flowchart TD
A["GET /models/config"] --> B["读取 configs.providers"]
B --> C["构造 Provider + Model 列表"]
C --> D{"是否异常?"}
D --> |否| E["返回 ModelConfig"]
D --> |是| F["返回默认 Google 配置"]
```

**图表来源**
- [api/routers/system.py:29-86](file://api/routers/system.py#L29-L86)

**章节来源**
- [api/routers/system.py:1-87](file://api/routers/system.py#L1-L87)

### Wiki路由(wiki)
- 职责：Wiki 导出、缓存读写、任务提交与进度流。
- 关键点：
  - POST /export/wiki：导出 Markdown 或 JSON，设置 Content-Disposition 安全文件名。
  - GET /local_repo/structure：扫描本地仓库树与 README。
  - GET /api/wiki_cache：读取缓存结构+页面，未命中返回 200 null。
  - DELETE /api/wiki_cache：可选鉴权后删除缓存。
  - GET /api/processed_projects：列出已处理项目。
  - POST /wiki/tasks：提交任务，返回 created/joined/from_cache。
  - GET /wiki/tasks：按 active/completed 过滤汇总。
  - GET /wiki/tasks/{task_id}：单任务状态。
  - GET /wiki/tasks/{task_id}/stream：SSE 推送 progress/done/error。
- 参数验证：WikiExportRequest、WikiTaskRequest、WikiTaskSummary/WikiTaskStatus 等。
- 错误处理：鉴权失败返回 401；任务不存在返回 404；删除失败返回 500。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "wiki 路由"
participant Registry as "任务注册表"
participant Service as "wiki 服务"
Client->>Router : POST /wiki/tasks {owner,repo,...}
Router->>Registry : submit(WikiTask.from_wiki_request(...), async_func=generate_repo_wiki)
Registry-->>Router : {task_id, status, created/joined/from_cache}
Router-->>Client : WikiTaskSubmitResult
Client->>Router : GET /wiki/tasks/{task_id}/stream
loop 轮询
Router->>Registry : get(task_id)
Registry-->>Router : task
Router-->>Client : event : progress | done | error
end
```

**图表来源**
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/schemas/wiki.py:71-125](file://api/schemas/wiki.py#L71-L125)

**章节来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/schemas/wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)

## 依赖关系分析
- 路由间耦合度低，均通过 FastAPI 的 include_router 组合，职责清晰。
- 路由对服务层的依赖集中在各自模块内，避免跨模块循环依赖。
- 外部依赖（LLM、嵌入、文件系统、Git）在服务层被隔离，路由仅关注协议与错误映射。

```mermaid
graph LR
AUTH["auth 路由"] --> CFG["配置"]
CHAT["chat 路由"] --> RESEARCH["research 服务"]
CODEMAP["codemap 路由"] --> CM_SVC["codemap 服务"]
REPO["repo 路由"] --> RAG["rag 索引"]
REPO --> REPO_SVC["repository 仓库"]
SYSTEM["system 路由"] --> CFG
WIKI["wiki 路由"] --> WIKI_SVC["wiki 服务"]
```

[此图为概念性依赖图，不直接映射具体源码文件]

**章节来源**
- [api/main.py:64-72](file://api/main.py#L64-L72)
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [api/routers/repo.py:1-79](file://api/routers/repo.py#L1-L79)
- [api/routers/system.py:1-87](file://api/routers/system.py#L1-L87)
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)

## 性能考量
- 心跳保活：repo/prepare 每 10s 发送 progress，避免代理/浏览器超时断开。
- 流式传输：chat 与 wiki 任务进度采用 SSE，减少首字节延迟，提升交互体验。
- 快速路径：repo/prepare 检测到已有索引立即返回 ready/done，避免重复工作。
- 错误分类：chat 路由将嵌入尺寸不一致等特定错误映射为明确状态码与提示，便于前端重试与降级。

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
- WebSocket 断连：chat 路由捕获 WebSocketDisconnect 并在 finally 中关闭连接，确保资源释放。
- 嵌入不一致：chat 路由识别 “All embeddings should be of the same size”，返回 500 与友好提示。
- 索引缺失：chat 路由捕获 RepoNotIndexedError，返回 425 提示先执行 /repo/prepare。
- 任务不存在：wiki 路由在查询与流式接口中返回 404，前端应回退到缓存读取。
- 鉴权失败：wiki 删除接口在启用鉴权时校验 authorization_code，失败返回 401。

**章节来源**
- [api/routers/chat.py:41-66](file://api/routers/chat.py#L41-L66)
- [api/routers/chat.py:84-105](file://api/routers/chat.py#L84-L105)
- [api/routers/wiki.py:180-216](file://api/routers/wiki.py#L180-L216)
- [api/routers/wiki.py:277-291](file://api/routers/wiki.py#L277-L291)

## 结论
DeepWiki-Open 的路由层以 FastAPI 为核心，围绕“协议适配、参数校验、错误映射、流式响应”四大要点展开。各路由模块职责清晰、耦合度低，配合 Pydantic 与 SSE/WebSocket/NDJSON 实现高吞吐、低延迟的交互体验。通过心跳保活与快速路径优化，系统在长时任务场景下具备良好稳定性。

[本节为总结，不直接分析具体文件]

## 附录：API调用示例与最佳实践

- 认证
  - GET /auth/status：确认是否需要鉴权。
  - POST /auth/validate：提交 code 校验，成功后再调用需鉴权的接口。
- 聊天
  - WebSocket /ws/chat：建立连接后发送 JSON {messages:[{role,content}]}, 逐块接收文本。
  - HTTP POST /chat/completions/stream：返回 SSE，适合不支持 WebSocket 的环境。
- 代码地图
  - WebSocket /ws/codemap：发送 CodeMapRequest，接收 NDJSON 事件。
  - HTTP POST /codemap/stream：同上的 HTTP 替代方案。
  - GET /codemap/file?repo_url=&type=&file_path=：读取仓库内文件内容。
- 仓库
  - POST /repo/prepare：预热索引，监听 event: progress/done/error。
  - GET /repo/index/status：轻量探测索引就绪。
- 系统
  - GET /health：健康检查。
  - GET /models/config：获取模型提供商与模型列表。
- Wiki
  - POST /export/wiki：导出 Markdown 或 JSON，注意 Content-Disposition 文件名编码。
  - GET /api/wiki_cache：读取缓存，未命中返回 200 null。
  - DELETE /api/wiki_cache：可选鉴权后删除缓存。
  - POST /wiki/tasks：提交任务，根据返回决定后续轮询。
  - GET /wiki/tasks/{task_id}/stream：SSE 轮询进度直至 done/error。

最佳实践
- 始终使用 Pydantic 模型作为请求体，利用 Field 与 ge/default 等约束减少无效请求。
- 对长时任务优先使用 SSE/WebSocket，避免阻塞式等待。
- 对代理/网关环境务必设置 Cache-Control 与 X-Accel-Buffering 头，防止缓冲导致的心跳丢失。
- 对鉴权敏感操作（如删除缓存）务必校验 authorization_code，失败及时返回 401。
- 对嵌入相关错误进行分类处理，给出可操作的提示与重试建议。

[本节为通用指导，不直接分析具体文件]