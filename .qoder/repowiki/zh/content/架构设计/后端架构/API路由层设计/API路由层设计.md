# API路由层设计

<cite>
**本文档引用的文件**
- [api/main.py](file://api/main.py)
- [api/routers/auth.py](file://api/routers/auth.py)
- [api/routers/chat.py](file://api/routers/chat.py)
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/routers/repo.py](file://api/routers/repo.py)
- [api/routers/codemap.py](file://api/routers/codemap.py)
- [api/routers/system.py](file://api/routers/system.py)
- [api/schemas/__init__.py](file://api/schemas/__init__.py)
- [api/schemas/auth.py](file://api/schemas/auth.py)
- [api/schemas/chat.py](file://api/schemas/chat.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
- [api/schemas/repo.py](file://api/schemas/repo.py)
- [api/schemas/codemap.py](file://api/schemas/codemap.py)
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

## 简介
本文件为 DeepWiki-Open 的 API 路由层提供架构文档，聚焦 FastAPI 路由的组织方式、请求处理流程与响应格式化规范。文档覆盖认证（auth）、聊天（chat）、Wiki（wiki）、仓库（repo）、代码地图（codemap）和系统（system）六大路由模块的职责划分，并说明路由装饰器使用、参数验证、错误处理和状态码管理的设计模式与最佳实践。

## 项目结构
后端以 FastAPI 应用为核心，入口位于 api/main.py，通过 include_router 将各功能模块的路由注册到统一应用中。路由按业务域拆分在 api/routers 下，每个模块负责一组相关端点；数据模型集中在 api/schemas 中，使用 Pydantic 进行请求/响应校验与序列化。

```mermaid
graph TB
A["FastAPI 应用<br/>api/main.py"] --> B["系统路由<br/>api/routers/system.py"]
A --> C["认证路由<br/>api/routers/auth.py"]
A --> D["仓库路由<br/>api/routers/repo.py"]
A --> E["Wiki 路由<br/>api/routers/wiki.py"]
A --> F["聊天路由<br/>api/routers/chat.py"]
A --> G["代码地图路由<br/>api/routers/codemap.py"]
subgraph "数据模型"
S1["schemas/__init__.py"]
S2["schemas/auth.py"]
S3["schemas/chat.py"]
S4["schemas/wiki.py"]
S5["schemas/repo.py"]
S6["schemas/codemap.py"]
end
B --- S1
C --- S2
D --- S5
E --- S4
F --- S3
G --- S6
```

图表来源
- [api/main.py:50-72](file://api/main.py#L50-L72)
- [api/routers/system.py:11-11](file://api/routers/system.py#L11-L11)
- [api/routers/auth.py:6-6](file://api/routers/auth.py#L6-L6)
- [api/routers/repo.py:15-15](file://api/routers/repo.py#L15-L15)
- [api/routers/wiki.py:36-36](file://api/routers/wiki.py#L36-L36)
- [api/routers/chat.py:12-12](file://api/routers/chat.py#L12-L12)
- [api/routers/codemap.py:11-11](file://api/routers/codemap.py#L11-L11)

章节来源
- [api/main.py:50-72](file://api/main.py#L50-L72)

## 核心组件
- 路由组织：每个业务域一个 router，统一挂载到 FastAPI 应用。
- 参数验证：所有请求体与查询参数均通过 Pydantic 模型声明，自动完成类型校验与错误提示。
- 流式响应：聊天、仓库索引、Wiki 任务进度等采用 SSE 或 WebSocket 实现实时推送。
- 错误处理：HTTPException 用于业务异常，WebSocket 内捕获连接断开与具体错误并返回友好消息。
- 状态码：遵循 REST 语义，如 400 参数错误、401 未授权、404 资源不存在、425 索引未完成、500 服务端错误。

章节来源
- [api/routers/auth.py:1-23](file://api/routers/auth.py#L1-L23)
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/routers/repo.py:1-79](file://api/routers/repo.py#L1-L79)
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [api/routers/system.py:1-87](file://api/routers/system.py#L1-L87)

## 架构总览
整体架构围绕“路由层 + 服务层 + 数据模型”分层展开：
- 路由层：定义 HTTP/WebSocket 端点，负责入参校验、鉴权检查、调用服务、封装响应。
- 服务层：封装业务逻辑（如 Wiki 生成、仓库索引、代码地图生成）。
- 数据模型：Pydantic 模型集中管理输入输出结构，保证一致性。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "FastAPI 路由"
participant Service as "业务服务"
participant Cache as "缓存/文件系统"
Client->>Router : "POST /repo/prepare"
Router->>Service : "prepare_repo_index(request)"
Service-->>Router : "SSE 事件流"
Router-->>Client : "event : ready/progress/done/error"
Client->>Router : "GET /wiki/tasks/{task_id}/stream"
Router->>Service : "registry.get(task_id)"
Service-->>Router : "任务状态"
Router-->>Client : "SSE event : progress/done/error"
```

图表来源
- [api/routers/repo.py:23-66](file://api/routers/repo.py#L23-L66)
- [api/routers/wiki.py:287-318](file://api/routers/wiki.py#L287-L318)

## 详细组件分析

### 认证路由（auth）
职责
- 提供认证开关状态查询与授权码校验接口。
- 根据配置决定是否启用 Wiki 访问鉴权。

关键端点
- GET /auth/status：返回是否启用认证。
- POST /auth/validate：校验授权码。

参数与响应
- 请求体 AuthorizationConfig.code 必填。
- 响应包含 success 布尔值。

错误处理
- 无显式异常抛出，成功与否由返回值表达。

```mermaid
flowchart TD
Start(["进入 /auth/validate"]) --> Validate["校验请求体 code 字段"]
Validate --> Compare{"code == WIKI_AUTH_CODE ?"}
Compare --> |是| Ok["返回 {success: true}"]
Compare --> |否| Fail["返回 {success: false}"]
Ok --> End(["结束"])
Fail --> End
```

图表来源
- [api/routers/auth.py:17-22](file://api/routers/auth.py#L17-L22)

章节来源
- [api/routers/auth.py:1-23](file://api/routers/auth.py#L1-L23)
- [api/schemas/auth.py:1-6](file://api/schemas/auth.py#L1-L6)

### 聊天路由（chat）
职责
- 提供基于 WebSocket 的聊天补全流式接口与 HTTP SSE 回退接口。
- 对最后一条消息角色进行校验，确保用户消息结尾。
- 捕获嵌入向量相关错误并转换为友好提示。

关键端点
- WS /ws/chat：WebSocket 流式聊天。
- POST /chat/completions/stream：HTTP SSE 流式聊天。

参数与响应
- 请求体 ChatCompletionRequest.messages 必填，且最后一条 role 必须为 user。
- 响应为 text/event-stream 流式片段。

错误处理
- 400：缺少消息或最后一条非 user。
- 425：仓库未索引。
- 500：嵌入向量不一致或检索器准备失败。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant WS as "WS /ws/chat"
participant Service as "research_chat"
participant Stream as "StreamingResponse"
Client->>WS : "发送 JSON 消息"
WS->>WS : "校验 messages 与 last role"
WS->>Service : "await research_chat(request)"
loop 迭代
Service-->>WS : "chunk"
WS-->>Client : "send_text(chunk)"
end
WS-->>Client : "close()"
```

图表来源
- [api/routers/chat.py:20-67](file://api/routers/chat.py#L20-L67)
- [api/routers/chat.py:69-117](file://api/routers/chat.py#L69-L117)

章节来源
- [api/routers/chat.py:1-117](file://api/routers/chat.py#L1-L117)
- [api/schemas/chat.py:1-26](file://api/schemas/chat.py#L1-L26)

### Wiki 路由（wiki）
职责
- 提供 Wiki 导出、本地仓库结构读取、缓存读写、任务提交与查询、SSE 进度流等功能。
- 支持 Markdown/JSON 导出，文件名安全编码。
- 任务状态机涵盖 pending/indexing/determining_structure/generating/completed/failed。

关键端点
- POST /export/wiki：导出 Wiki 为 Markdown 或 JSON。
- GET /local_repo/structure：获取本地仓库树与 README。
- GET /api/wiki_cache：读取缓存。
- DELETE /api/wiki_cache：删除缓存（可选鉴权）。
- GET /api/processed_projects：列出已处理项目。
- POST /wiki/tasks：提交 Wiki 生成任务。
- GET /wiki/tasks：列出任务（active/completed/全部）。
- GET /wiki/tasks/{task_id}：查询单个任务状态。
- GET /wiki/tasks/{task_id}/stream：SSE 进度流。

参数与响应
- 导出请求包含 repo_url、pages、format。
- 任务提交返回 WikiTaskSubmitResult（task_id、status、created/joined/from_cache）。
- 任务状态返回 WikiTaskStatus（含 WikiStructureModel）。

错误处理
- 400：语言不支持或缺少 path。
- 401：鉴权码无效。
- 404：任务不存在或缓存不存在。
- 500：服务器内部错误。

```mermaid
flowchart TD
Submit(["POST /wiki/tasks"]) --> Registry["registry.submit(WikiTask, generate_repo_wiki)"]
Registry --> Result{"结果分支"}
Result --> |created| Created["返回 created"]
Result --> |joined| Joined["返回 joined"]
Result --> |from_cache| Cached["返回 from_cache"]
```

图表来源
- [api/routers/wiki.py:234-244](file://api/routers/wiki.py#L234-L244)

章节来源
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/schemas/wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)
- [api/schemas/repo.py:1-60](file://api/schemas/repo.py#L1-L60)

### 仓库路由（repo）
职责
- 提供仓库索引预热（prepare）与索引状态查询。
- 使用 SSE 推送索引进度，心跳间隔避免代理超时。

关键端点
- POST /repo/prepare：触发索引预热，返回事件流。
- GET /repo/index/status：轻量就绪探测。

参数与响应
- 请求体 RepoPrepareRequest（继承自 RepoRequestBase）。
- 响应事件：ready/progress/done/error。

错误处理
- 任务异常时通过 event: error 上报。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "POST /repo/prepare"
participant Task as "asyncio.create_task(prepare_index)"
participant Stream as "SSE 流"
Client->>Router : "提交 prepare 请求"
Router->>Task : "创建后台任务"
loop 每 10s 心跳
Router-->>Stream : "event : progress"
end
Task-->>Router : "done/exception"
Router-->>Stream : "event : done/error"
```

图表来源
- [api/routers/repo.py:23-66](file://api/routers/repo.py#L23-L66)

章节来源
- [api/routers/repo.py:1-79](file://api/routers/repo.py#L1-L79)
- [api/schemas/repo.py:1-60](file://api/schemas/repo.py#L1-L60)

### 代码地图路由（codemap）
职责
- 提供代码地图生成的 WebSocket 与 HTTP SSE 两种通道。
- 提供从克隆/本地仓库读取文件内容的接口。

关键端点
- WS /ws/codemap：WebSocket 流式生成代码地图。
- POST /codemap/stream：HTTP 回退流式生成。
- GET /codemap/file：读取仓库文件内容。

参数与响应
- 请求体 CodeMapRequest（包含 question 与仓库信息）。
- 响应为 NDJSON 事件流或文件内容对象。

错误处理
- 404：文件不存在。
- 400：参数错误。
- 500：其他异常。

```mermaid
classDiagram
class CodeMapRequest {
+question : str
+owner : str
+repo : str
+type : str
}
class CodeMapSection {
+id : str
+title : str
+guide : str
+diagram : str
+steps : list[CodeMapStep]
}
class CodeMapStep {
+id : str
+label : str
+code : str
+citation : CodeMapCitation
}
class CodeMapCitation {
+file_path : str
+start_line : int
+end_line : int
+snippet : str
}
CodeMapRequest --> CodeMapSection : "生成"
CodeMapSection --> CodeMapStep : "包含"
CodeMapStep --> CodeMapCitation : "引用"
```

图表来源
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

章节来源
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

### 系统路由（system）
职责
- 健康检查、语言配置与模型配置查询。

关键端点
- GET /health：健康检查。
- GET /lang/config：语言配置。
- GET /models/config：可用模型提供者与模型列表。

参数与响应
- 无复杂参数，返回结构化配置对象。

错误处理
- 模型配置构建失败时返回默认配置，避免前端崩溃。

章节来源
- [api/routers/system.py:1-87](file://api/routers/system.py#L1-L87)

## 依赖关系分析
- 路由层依赖 schemas 中的 Pydantic 模型进行参数校验与响应序列化。
- chat、repo、codemap 路由依赖 services 层执行实际业务逻辑（如 research_chat、prepare_repo_index、generate_codemap）。
- wiki 路由依赖 registry 与 services.wiki 的任务管理与生成逻辑。

```mermaid
graph LR
Auth["auth.py"] --> SAuth["schemas/auth.py"]
Chat["chat.py"] --> SChat["schemas/chat.py"]
Repo["repo.py"] --> SRepo["schemas/repo.py"]
Wiki["wiki.py"] --> SWiki["schemas/wiki.py"]
Codemap["codemap.py"] --> SCodemap["schemas/codemap.py"]
System["system.py"] --> SModels["schemas/models.py"]
```

图表来源
- [api/schemas/__init__.py:1-64](file://api/schemas/__init__.py#L1-L64)

章节来源
- [api/schemas/__init__.py:1-64](file://api/schemas/__init__.py#L1-L64)

## 性能考虑
- 流式传输：聊天、仓库索引、Wiki 任务进度均采用 SSE 或 WebSocket，降低首字节延迟。
- 心跳机制：仓库索引每 10 秒发送一次心跳，避免代理超时中断长连接。
- 缓存策略：Wiki 缓存减少重复计算，导出接口直接生成文件流。
- 错误快速失败：参数校验与前置检查尽早返回，避免不必要的服务调用。

## 故障排查指南
- 聊天流式错误：检查最后一条消息是否为 user，确认嵌入向量尺寸一致性与检索器准备情况。
- 仓库索引失败：查看 event: error 中的异常信息，确认仓库 URL 与类型正确。
- Wiki 任务 404：任务可能已被清理，前端应回退到 Wiki 缓存。
- 鉴权失败：确认 WIKI_AUTH_MODE 与 WIKI_AUTH_CODE 配置是否正确。

章节来源
- [api/routers/chat.py:41-63](file://api/routers/chat.py#L41-L63)
- [api/routers/repo.py:47-57](file://api/routers/repo.py#L47-L57)
- [api/routers/wiki.py:277-284](file://api/routers/wiki.py#L277-L284)
- [api/routers/auth.py:9-14](file://api/routers/auth.py#L9-L14)

## 结论
DeepWiki-Open 的 API 路由层以 FastAPI 为核心，按业务域清晰划分路由模块，结合 Pydantic 模型实现强类型校验，并通过 SSE 与 WebSocket 提供高效的流式交互。统一的错误处理与状态码管理提升了可维护性与用户体验。建议在实际部署中结合监控与日志，持续优化流式连接的稳定性与错误恢复能力。