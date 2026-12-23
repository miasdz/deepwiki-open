# API参考文档

<cite>
**本文档引用的文件**
- [main.py](file://api/main.py)
- [wiki.py](file://api/routers/wiki.py)
- [chat.py](file://api/routers/chat.py)
- [system.py](file://api/routers/system.py)
- [auth.py](file://api/routers/auth.py)
- [__init__.py](file://api/schemas/__init__.py)
- [wiki.py](file://api/schemas/wiki.py)
- [chat.py](file://api/schemas/chat.py)
- [auth.py](file://api/schemas/auth.py)
- [config.py](file://api/config.py)
- [test_api.py](file://tests/api/test_api.py)
- [route.ts](file://src/app/api/wiki/tasks/route.ts)
- [route.ts](file://src/app/api/chat/stream/route.ts)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考虑](#性能考虑)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本API参考文档面向DeepWiki后端服务，提供完整的RESTful与WebSocket接口规范，覆盖：
- Wiki任务管理（提交、查询、流式进度）
- 聊天对话（HTTP流式与WebSocket）
- 系统管理（健康检查、模型配置、语言配置）
- 认证校验（可选的Wiki访问授权码）

文档包含每个端点的HTTP方法、URL模式、请求/响应体定义、错误码说明、调用示例、客户端实现要点以及性能优化建议。同时给出API版本管理与向后兼容策略说明。

## 项目结构
后端基于FastAPI构建，路由按功能模块拆分到routers目录，数据模型集中在schemas目录，运行时配置集中于config.py。前端通过Next.js代理转发至后端服务。

```mermaid
graph TB
subgraph "前端(Next.js)"
FE_Wiki["/api/wiki/* 代理"]
FE_Chat["/api/chat/stream 代理"]
end
subgraph "后端(FastAPI)"
Main["应用入口<br/>挂载路由"]
Router_Auth["/auth/*"]
Router_System["/system/*"]
Router_Wiki["/wiki/*, /local_repo/*, /export/*, /api/wiki_cache, /api/processed_projects"]
Router_Chat["/ws/chat, /chat/completions/stream"]
end
FE_Wiki --> Main
FE_Chat --> Main
Main --> Router_Auth
Main --> Router_System
Main --> Router_Wiki
Main --> Router_Chat
```

**图表来源**
- [main.py:50-72](file://api/main.py#L50-L72)
- [auth.py:1-23](file://api/routers/auth.py#L1-L23)
- [system.py:1-87](file://api/routers/system.py#L1-L87)
- [wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [chat.py:1-117](file://api/routers/chat.py#L1-L117)

**章节来源**
- [main.py:1-119](file://api/main.py#L1-L119)

## 核心组件
- 路由层：按功能划分，统一在应用入口注册
- 数据模型：Pydantic模型定义请求/响应结构
- 配置中心：加载生成器、嵌入器、仓库过滤、语言等配置
- 流式处理：SSE与WebSocket双通道支持

**章节来源**
- [__init__.py:1-64](file://api/schemas/__init__.py#L1-L64)
- [config.py:1-593](file://api/config.py#L1-L593)

## 架构总览
后端采用模块化路由+集中配置+多提供者模型接入的架构。所有路由在应用启动时动态挂载，提供统一的OpenAPI/Swagger文档能力。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Next as "Next代理"
participant FastAPI as "FastAPI应用"
participant Router as "功能路由"
participant Service as "业务服务"
participant Provider as "LLM/Embedding提供方"
Client->>Next : 发起请求
Next->>FastAPI : 转发到后端
FastAPI->>Router : 匹配路由
Router->>Service : 执行业务逻辑
Service->>Provider : 调用模型/嵌入服务
Provider-->>Service : 返回结果/流
Service-->>Router : 组装响应
Router-->>FastAPI : 返回响应
FastAPI-->>Next : 返回响应
Next-->>Client : 返回响应/流
```

**图表来源**
- [main.py:50-72](file://api/main.py#L50-L72)
- [chat.py:69-117](file://api/routers/chat.py#L69-L117)
- [wiki.py:234-319](file://api/routers/wiki.py#L234-L319)

## 详细组件分析

### 认证接口
- GET /auth/status
  - 作用：查询是否启用Wiki访问授权
  - 响应：{"auth_required": boolean}
- POST /auth/validate
  - 作用：校验授权码
  - 请求体：AuthorizationConfig { code: string }
  - 响应：{"success": boolean}

注意：当启用WIKI_AUTH_MODE时，删除Wiki缓存接口需要携带authorization_code参数进行校验。

**章节来源**
- [auth.py:1-23](file://api/routers/auth.py#L1-L23)
- [auth.py:1-6](file://api/schemas/auth.py#L1-L6)
- [config.py:59-63](file://api/config.py#L59-L63)

### 系统管理接口
- GET /health
  - 作用：健康检查
  - 响应：{ status: "healthy", timestamp: ISO时间, service: "deepwiki-api" }
- GET /lang/config
  - 作用：获取语言配置（支持的语言与默认值）
  - 响应：lang_config对象
- GET /models/config
  - 作用：获取可用模型提供者及其模型列表
  - 响应：ModelConfig { providers: Provider[], defaultProvider: string }

**章节来源**
- [system.py:1-87](file://api/routers/system.py#L1-L87)
- [__init__.py:11-15](file://api/schemas/__init__.py#L11-L15)

### Wiki任务管理接口
- POST /wiki/tasks
  - 作用：提交Wiki生成任务（幂等：已存在活跃任务则加入；已有缓存则直接返回from_cache）
  - 请求体：WikiTaskRequest（包含repo_url、language等）
  - 响应：WikiTaskSubmitResult { id, owner, repo, repo_type, language, status, submitted_at, ... }
- GET /wiki/tasks?status=active|completed
  - 作用：列出任务（active仅活跃；completed仅已完成；省略status为已完成+排队）
  - 响应：list[WikiTaskSummary]
- GET /wiki/tasks/{task_id}
  - 作用：查询单个任务状态与进度
  - 响应：WikiTaskStatus（含wiki_structure可选字段）
- GET /wiki/tasks/{task_id}/stream
  - 作用：SSE流式推送任务进度事件（progress/done/error）
  - 响应：text/event-stream，事件格式见下方

其他Wiki相关接口：
- POST /export/wiki
  - 作用：导出Wiki内容为Markdown或JSON文件下载
  - 请求体：WikiExportRequest { repo_url, pages, format }
  - 响应：二进制文件（Content-Disposition设置文件名）
- GET /local_repo/structure?path=...
  - 作用：读取本地仓库的文件树与README内容
  - 响应：{ file_tree: string, readme: string }
- GET /api/wiki_cache?owner=&repo=&repo_type=&language=
  - 作用：读取指定仓库的Wiki缓存（未命中返回200空体）
- DELETE /api/wiki_cache?owner=&repo=&repo_type=&language=&authorization_code=...
  - 作用：删除指定Wiki缓存（受授权码保护）
- GET /api/processed_projects
  - 作用：列出已处理的仓库项目

SSE事件协议（/wiki/tasks/{task_id}/stream）：
- event: progress | done | error
- data: JSON字符串（WikiTaskStatus序列化结果）

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "Wiki路由"
participant Registry as "任务注册表"
participant Service as "Wiki服务"
Client->>Router : POST /wiki/tasks (WikiTaskRequest)
Router->>Registry : submit(WikiTask.from_wiki_request(...))
Registry-->>Router : WikiTaskSubmitResult
Router-->>Client : 200 + 提交结果
Client->>Router : GET /wiki/tasks/{id}/stream
Router->>Registry : get(id)
loop 轮询直到终端状态
Registry-->>Router : Task Status
Router-->>Client : event : progress|done|error
end
```

**图表来源**
- [wiki.py:234-319](file://api/routers/wiki.py#L234-L319)

**章节来源**
- [wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)

### 聊天对话接口
- WebSocket /ws/chat
  - 作用：建立WebSocket连接，接收流式回复
  - 消息：ChatCompletionRequest { messages: ChatMessage[], research_iteration?: int }
  - 错误：若最后一条消息非user角色或无消息，返回错误文本
- POST /chat/completions/stream
  - 作用：HTTP SSE流式回复
  - 请求体：ChatCompletionRequest
  - 响应：text/event-stream

错误映射（HTTP）：
- 400：缺少消息或最后一条消息不是user
- 425：仓库未索引（RepoNotIndexedError）
- 500：嵌入向量不一致或检索器准备失败

```mermaid
sequenceDiagram
participant Client as "客户端"
participant WS as "WebSocket路由"
participant Service as "Research服务"
Client->>WS : 连接 /ws/chat
WS->>WS : 接收并校验消息
WS->>Service : research_chat(request)
loop 流式片段
Service-->>WS : chunk
WS-->>Client : 发送chunk
end
WS-->>Client : close()
```

**图表来源**
- [chat.py:20-67](file://api/routers/chat.py#L20-L67)

**章节来源**
- [chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [chat.py:1-26](file://api/schemas/chat.py#L1-L26)

### 数据模型概览
- AuthorizationConfig：授权码校验请求体
- ChatMessage：聊天消息（role/content/mode）
- ChatCompletionRequest：聊天完成请求（messages/research_iteration）
- WikiPage/WikiSection/WikiStructureModel：Wiki结构与页面
- WikiCacheData/WikiCacheRequest：Wiki缓存读写模型
- WikiExportRequest：导出请求
- ProcessedProjectEntry/WikiTaskSummary/WikiTaskStatus：任务摘要与状态
- Model/Provider/ModelConfig：模型配置

**章节来源**
- [__init__.py:1-64](file://api/schemas/__init__.py#L1-L64)
- [wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)
- [chat.py:1-26](file://api/schemas/chat.py#L1-L26)
- [auth.py:1-6](file://api/schemas/auth.py#L1-L6)

## 依赖关系分析
- 路由依赖：
  - wiki路由依赖服务层（registry、generate_repo_wiki、export_wiki等）
  - chat路由依赖research服务
  - system路由依赖配置中心
- 配置依赖：
  - config.py加载generator.json、embedder.json、repo.json、lang.json，并提供get_model_config/get_embedder等工具
- 前端代理：
  - Next.js将/api/wiki/*与/api/chat/stream转发到后端SERVER_BASE_URL

```mermaid
graph LR
A["main.py"] --> B["routers/auth.py"]
A --> C["routers/system.py"]
A --> D["routers/wiki.py"]
A --> E["routers/chat.py"]
D --> F["services.wiki.*"]
E --> G["services.research"]
C --> H["config.py"]
I["Next代理 route.ts"] --> A
```

**图表来源**
- [main.py:50-72](file://api/main.py#L50-L72)
- [route.ts:1-41](file://src/app/api/wiki/tasks/route.ts#L1-L41)
- [route.ts:1-114](file://src/app/api/chat/stream/route.ts#L1-L114)

**章节来源**
- [config.py:1-593](file://api/config.py#L1-L593)

## 性能考虑
- 流式传输：
  - 聊天使用SSE或WebSocket，避免大响应阻塞
  - Wiki任务进度使用SSE事件流，前端可实时渲染
- 缓存与去重：
  - Wiki任务提交采用“创建/加入/从缓存”策略，减少重复计算
  - Wiki缓存按仓库与语言维度存储，读取为空时返回200空体以适配前端
- 并发与轮询：
  - SSE流中服务端每1秒轮询一次任务状态，避免过度负载
- 配置与提供者：
  - 支持多提供者（Google/OpenAI/LiteLLM/Ollama/Bedrock/Azure/Dashscope/Anthropic），可按需切换
  - Embedder类型可通过环境变量选择，提升嵌入效率

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
常见错误与处理：
- 400：请求体校验失败（如缺少messages或最后一条消息非user）
- 401：Wiki缓存删除未提供或校验失败的authorization_code
- 404：任务不存在或本地仓库路径无效
- 425：仓库未索引（需先提交Wiki任务或确保索引完成）
- 500：嵌入向量尺寸不一致、检索器准备失败、导出或缓存操作异常

定位建议：
- 查看后端日志（logger输出）
- 检查环境变量与配置文件（OPENAI_API_KEY、GOOGLE_API_KEY、DEEPWIKI_AUTH_MODE等）
- 使用/health确认服务可用性
- 使用GET /models/config与GET /lang/config确认配置加载正确

**章节来源**
- [chat.py:69-117](file://api/routers/chat.py#L69-L117)
- [wiki.py:180-217](file://api/routers/wiki.py#L180-L217)
- [system.py:14-21](file://api/routers/system.py#L14-L21)

## 结论
本API参考文档覆盖了DeepWiki后端的Wiki任务、聊天对话与系统管理等核心接口，明确了请求/响应结构、错误码与流式协议。结合Next.js代理与多提供者配置，可在不同环境中灵活部署与扩展。建议在客户端侧实现重试与断线重连机制，并在服务端关注缓存与流式性能优化。

[本节为总结性内容，不直接分析具体文件]

## 附录

### API版本管理与向后兼容性
- 当前API版本：0.1.0（FastAPI title/version）
- 向后兼容策略：
  - WikiTaskSummary接受submittedAt别名字段，保持旧版客户端可用
  - Wiki缓存读取在未命中时返回200空体，前端无需特殊处理
- 迁移建议：
  - 新客户端优先使用WikiTaskSummary的snake_case字段（submitted_at）
  - 逐步弃用非标准字段名，确保序列化一致性

**章节来源**
- [main.py:50-54](file://api/main.py#L50-L54)
- [wiki.py:93-125](file://api/schemas/wiki.py#L93-L125)

### 实际调用示例与客户端实现要点
- HTTP流式聊天示例（Python requests）：
  - 目标URL：http://localhost:8000/chat/completions/stream
  - 请求体：{ repo_url, messages: [{ role: "user", content }] }
  - 处理方式：iter_content逐块解码输出
- Next.js代理：
  - /api/wiki/tasks与/api/chat/stream均转发至后端SERVER_BASE_URL
  - 流式响应需设置Accept: text/event-stream并透传Content-Type

**章节来源**
- [test_api.py:1-64](file://tests/api/test_api.py#L1-L64)
- [route.ts:1-41](file://src/app/api/wiki/tasks/route.ts#L1-L41)
- [route.ts:1-114](file://src/app/api/chat/stream/route.ts#L1-L114)