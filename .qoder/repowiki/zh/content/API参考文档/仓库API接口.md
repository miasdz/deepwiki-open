# 仓库API接口

<cite>
**本文引用的文件**   
- [main.py](file://api/main.py)
- [repo.py](file://api/routers/repo.py)
- [codemap.py](file://api/routers/codemap.py)
- [wiki.py](file://api/routers/wiki.py)
- [repository.py](file://api/repository.py)
- [research.py](file://api/services/research.py)
- [codemap_service.py](file://api/services/codemap.py)
- [schemas_repo.py](file://api/schemas/repo.py)
- [schemas_codemap.py](file://api/schemas/codemap.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与优化建议](#性能与优化建议)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：API端点清单与示例](#附录api端点清单与示例)

## 简介
本文件面向“仓库API接口”的完整文档，聚焦于以下能力：
- 仓库准备与索引（Git克隆、分支/浅克隆策略、索引状态探测）
- 代码分析与检索增强生成（RAG）
- 代码映射（CodeMap）生成与可视化（NDJSON/WebSocket流式输出）
- Wiki任务提交、进度流与导出
- 本地仓库结构提取与文件内容读取
- 错误处理、超时配置与重试机制

文档以FastAPI后端为核心，结合服务层与数据模型，提供端到端的RESTful接口说明、调用示例与最佳实践。

## 项目结构
后端采用模块化组织：
- api/main.py：应用入口，注册路由与CORS
- api/routers/*：HTTP/WebSocket路由定义
- api/services/*：业务逻辑（研究/RAG、代码映射等）
- api/schemas/*：请求/响应数据模型
- api/repository.py：Git仓库下载与路径管理

```mermaid
graph TB
A["FastAPI 应用<br/>api/main.py"] --> B["路由: repo<br/>api/routers/repo.py"]
A --> C["路由: codemap<br/>api/routers/codemap.py"]
A --> D["路由: wiki<br/>api/routers/wiki.py"]
B --> E["服务: research<br/>api/services/research.py"]
C --> F["服务: codemap<br/>api/services/codemap.py"]
E --> G["仓库工具<br/>api/repository.py"]
F --> G
B --> H["Schema: repo<br/>api/schemas/repo.py"]
C --> I["Schema: codemap<br/>api/schemas/codemap.py"]
```

图表来源
- [main.py:50-72](file://api/main.py#L50-L72)
- [repo.py:1-79](file://api/routers/repo.py#L1-L79)
- [codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [research.py:1-311](file://api/services/research.py#L1-L311)
- [codemap_service.py:1-308](file://api/services/codemap.py#L1-L308)
- [repository.py:1-230](file://api/repository.py#L1-L230)
- [schemas_repo.py:1-60](file://api/schemas/repo.py#L1-L60)
- [schemas_codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

章节来源
- [main.py:50-72](file://api/main.py#L50-L72)

## 核心组件
- FastAPI应用与路由注册：统一挂载repo、codemap、wiki等模块路由，并启用CORS。
- 仓库准备与索引：通过SSE流式返回进度事件，支持心跳保活与快速命中缓存。
- RAG检索与研究对话：基于问题检索相关代码片段，构建上下文并进行流式回答。
- CodeMap生成：两阶段LLM流程（骨架+富化），NDJSON/WebSocket流式输出，含引用定位校正。
- Wiki任务：提交、查询、SSE进度流与导出。
- 本地仓库结构提取与文件读取：安全路径校验，防止目录穿越。

章节来源
- [main.py:50-72](file://api/main.py#L50-L72)
- [repo.py:23-79](file://api/routers/repo.py#L23-L79)
- [research.py:37-79](file://api/services/research.py#L37-L79)
- [codemap_service.py:220-308](file://api/services/codemap.py#L220-L308)
- [wiki.py:234-319](file://api/routers/wiki.py#L234-L319)
- [codemap.py:52-69](file://api/routers/codemap.py#L52-L69)

## 架构总览
下图展示从客户端到后端各模块的关键交互路径，包括仓库准备、RAG检索、CodeMap生成与Wiki任务流。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant RepoRouter as "路由 : /repo"
participant ResearchSvc as "服务 : research"
participant RepoUtil as "仓库工具 : repository"
participant CodemapRouter as "路由 : /codemap"
participant CodemapSvc as "服务 : codemap"
participant WikiRouter as "路由 : /wiki"
Client->>RepoRouter : POST /repo/prepare
RepoRouter->>ResearchSvc : prepare_repo_index(request)
ResearchSvc->>RepoUtil : 下载/检查仓库
ResearchSvc-->>RepoRouter : RAG就绪/异常
RepoRouter-->>Client : SSE : progress/done/error
Client->>CodemapRouter : WS /ws/codemap 或 POST /codemap/stream
CodemapRouter->>CodemapSvc : generate_codemap(request)
CodemapSvc-->>Client : NDJSON : phase/codemap/done
Client->>WikiRouter : POST /wiki/tasks
WikiRouter-->>Client : 任务ID/状态
Client->>WikiRouter : GET /wiki/tasks/{id}/stream
WikiRouter-->>Client : SSE : progress/done/error
```

图表来源
- [repo.py:23-66](file://api/routers/repo.py#L23-L66)
- [research.py:37-79](file://api/services/research.py#L37-L79)
- [codemap.py:14-49](file://api/routers/codemap.py#L14-L49)
- [codemap_service.py:220-308](file://api/services/codemap.py#L220-L308)
- [wiki.py:234-319](file://api/routers/wiki.py#L234-L319)

## 详细组件分析

### 仓库准备与索引（/repo）
- 功能要点
  - 预热索引：POST /repo/prepare，SSE流式返回进度事件；若已存在索引则立即返回ready/done。
  - 心跳保活：固定间隔发送progress事件，避免代理/网关超时。
  - 索引状态探测：GET /repo/index/status，轻量级判断是否已建索引。
- 关键实现
  - 使用StreamingResponse输出text/event-stream，禁用缓冲。
  - 后台任务执行prepare_repo_index，异常时通过error事件上报。
- 典型调用示例
  - POST /repo/prepare
    - 请求体字段参考 schemas_repo.RepoPrepareRequest
    - 响应：SSE事件序列（progress/done/error）
  - GET /repo/index/status?repo_url=...&type=github
    - 响应：{"ready": true|false}

```mermaid
flowchart TD
Start(["进入 /repo/prepare"]) --> CheckCache["检查索引是否存在"]
CheckCache --> |存在| EmitReady["发送 ready/done 事件"] --> End(["结束"])
CheckCache --> |不存在| StartTask["创建后台任务 prepare_repo_index"]
StartTask --> Loop["循环等待任务完成"]
Loop --> Timeout{"每10秒超时?"}
Timeout --> |是| Heartbeat["发送 progress 事件"] --> Loop
Timeout --> |否| Done{"任务完成?"}
Done --> |否| Loop
Done --> |是| Success{"是否有异常?"}
Success --> |是| ErrorEvent["发送 error 事件"] --> End
Success --> |否| DoneEvent["发送 done 事件"] --> End
```

图表来源
- [repo.py:23-66](file://api/routers/repo.py#L23-L66)
- [research.py:37-79](file://api/services/research.py#L37-L79)

章节来源
- [repo.py:1-79](file://api/routers/repo.py#L1-L79)
- [schemas_repo.py:1-60](file://api/schemas/repo.py#L1-L60)
- [research.py:37-79](file://api/services/research.py#L37-L79)

### Git仓库克隆与分支管理（repository.py）
- 功能要点
  - 支持GitHub/GitLab/Bitbucket三种类型仓库的克隆。
  - 私有仓库访问令牌注入：按平台规则构造URL认证信息。
  - 浅克隆与单分支：默认使用depth=1与single-branch以降低体积与时间。
  - 本地仓库支持：直接指向本地路径，无需克隆。
- 安全与健壮性
  - 异常清理装饰器：捕获Git命令错误，屏蔽敏感令牌。
  - 路径解析：区分URL与本地路径，计算保存路径与名称。
- 典型用法
  - 初始化Repo对象后调用download(force=False)进行按需克隆。
  - save_path属性用于后续索引与文件读取。

```mermaid
classDiagram
class Repo {
+string repo_url
+string repo_type
+string root_path
+string access_token
+name() string
+is_local() bool
+save_path() string
+downloaded() bool
+download(force) void
}
class GitRepo {
+clone_from(url, to_path, **kwargs)
}
Repo --> GitRepo : "使用GitPython克隆"
```

图表来源
- [repository.py:140-230](file://api/repository.py#L140-L230)

章节来源
- [repository.py:1-230](file://api/repository.py#L1-L230)

### 代码分析与RAG检索（services/research.py）
- 功能要点
  - prepare_repo_index：构建RAG检索器，支持包含/排除目录与文件过滤。
  - research_chat：基于最后一条用户消息进行RAG检索，组装上下文并流式回答。
  - Token限制保护：超过阈值时跳过检索或降级简化提示词。
- 关键流程
  - 缓存复用：相同参数组合复用RAG实例。
  - 深度研究模式：根据迭代次数选择不同系统提示词。
  - 容错回退：遇到Token超限自动切换简化提示词。

```mermaid
sequenceDiagram
participant Router as "路由 : chat"
participant Svc as "服务 : research"
participant RAG as "RAG检索器"
participant LLM as "ChatStreamer"
Router->>Svc : research_chat(request)
Svc->>Svc : 检查token大小
Svc->>RAG : aprepare_retriever(...)
Svc->>RAG : acall(query, language)
RAG-->>Svc : documents[]
Svc->>LLM : respond_stream(prompt)
LLM-->>Router : 流式文本块
```

图表来源
- [research.py:37-79](file://api/services/research.py#L37-L79)
- [research.py:82-311](file://api/services/research.py#L82-L311)

章节来源
- [research.py:1-311](file://api/services/research.py#L1-L311)

### 代码映射生成（CodeMap）
- 功能要点
  - WebSocket与HTTP两种流式通道：/ws/codemap（WebSocket）、/codemap/stream（NDJSON）。
  - 两阶段生成：先骨架（sections/steps/citations），再富化（guide/diagram）。
  - 引用定位校正：在真实源码中搜索snippet，修正start_line/end_line。
  - 文件读取：/codemap/file 安全读取仓库内文件内容。
- 数据模型
  - CodeMapRequest：继承RepoRequestBase，新增question字段。
  - CodeMap/Section/Step/Citation：结构化结果，便于前端渲染与跳转。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "路由 : /codemap"
participant Svc as "服务 : codemap"
participant RAG as "RAG检索器"
participant LLM as "ChatStreamer"
Client->>Router : WS /ws/codemap 或 POST /codemap/stream
Router->>Svc : generate_codemap(request)
Svc->>RAG : aprepare_retriever(...)
Svc->>RAG : acall(question)
RAG-->>Svc : documents[]
Svc->>LLM : 生成骨架(JSON)
LLM-->>Svc : JSON(骨架)
Svc->>LLM : 富化(JSON)
LLM-->>Svc : JSON(富化)
Svc-->>Client : NDJSON : phase/codemap/done
```

图表来源
- [codemap.py:14-49](file://api/routers/codemap.py#L14-L49)
- [codemap_service.py:220-308](file://api/services/codemap.py#L220-L308)
- [schemas_codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

章节来源
- [codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [codemap_service.py:1-308](file://api/services/codemap.py#L1-L308)
- [schemas_codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

### Wiki任务与导出（/wiki）
- 功能要点
  - 任务提交：POST /wiki/tasks，get-or-create语义，返回created/joined/from_cache。
  - 任务列表与详情：GET /wiki/tasks、GET /wiki/tasks/{task_id}。
  - 进度流：GET /wiki/tasks/{task_id}/stream，SSE推送progress/done/error。
  - 导出：POST /export/wiki，支持Markdown/JSON格式下载。
  - 本地仓库结构：GET /local_repo/structure，返回文件树与README内容。
  - 缓存管理：GET/DELETE /api/wiki_cache，支持语言维度缓存。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Wiki as "路由 : /wiki"
participant Registry as "任务注册表"
participant Cache as "Wiki缓存"
Client->>Wiki : POST /wiki/tasks
Wiki->>Registry : submit(WikiTask)
Registry-->>Wiki : created/joined/from_cache
Wiki-->>Client : WikiTaskSubmitResult
Client->>Wiki : GET /wiki/tasks/{id}/stream
Wiki->>Registry : get(task_id)
loop 轮询
Registry-->>Wiki : status
Wiki-->>Client : SSE progress/done/error
end
Client->>Wiki : POST /export/wiki
Wiki->>Cache : export_wiki(...)
Wiki-->>Client : 文件下载(Markdown/JSON)
```

图表来源
- [wiki.py:53-94](file://api/routers/wiki.py#L53-L94)
- [wiki.py:97-152](file://api/routers/wiki.py#L97-L152)
- [wiki.py:155-216](file://api/routers/wiki.py#L155-L216)
- [wiki.py:234-319](file://api/routers/wiki.py#L234-L319)

章节来源
- [wiki.py:1-319](file://api/routers/wiki.py#L1-L319)

## 依赖关系分析
- 路由与服务解耦：routers仅负责协议适配，services承载业务逻辑。
- 仓库工具独立：repository.py封装Git操作，被多个服务复用。
- Schema集中管理：请求/响应模型清晰，便于前后端契约对齐。
- 外部依赖：FastAPI、GitPython、RAG组件、LLM客户端（多提供商）。

```mermaid
graph LR
R1["routers/repo.py"] --> S1["services/research.py"]
R2["routers/codemap.py"] --> S2["services/codemap.py"]
R3["routers/wiki.py"] --> S3["services/wiki/*"]
S1 --> U1["repository.py"]
S2 --> U1
R1 --> M1["schemas/repo.py"]
R2 --> M2["schemas/codemap.py"]
```

图表来源
- [repo.py:1-79](file://api/routers/repo.py#L1-L79)
- [codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [research.py:1-311](file://api/services/research.py#L1-L311)
- [codemap_service.py:1-308](file://api/services/codemap.py#L1-L308)
- [repository.py:1-230](file://api/repository.py#L1-L230)
- [schemas_repo.py:1-60](file://api/schemas/repo.py#L1-L60)
- [schemas_codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

章节来源
- [main.py:50-72](file://api/main.py#L50-L72)

## 性能与优化建议
- 浅克隆与单分支：默认depth=1与single-branch，显著降低网络与磁盘占用。
- 索引缓存：prepare_repo_index内部缓存RAG实例，减少重复构建成本。
- 流式输出：SSE/NDJSON/WebSocket避免长连接阻塞，提升用户体验。
- Token控制：对输入长度进行检查与降级，避免超限失败。
- 心跳保活：固定间隔发送progress事件，规避代理/网关超时。
- 文件读取安全：严格路径校验，防止目录穿越攻击。

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
- 仓库未索引
  - 现象：聊天/分析前未调用准备接口，可能触发超时或空结果。
  - 处理：先调用POST /repo/prepare，或通过GET /repo/index/status确认ready。
- Git克隆失败
  - 现象：私有仓库鉴权失败、网络错误或Git环境缺失。
  - 处理：检查access_token、平台类型与网络连通性；确保git可用。
- 大文件或编码问题
  - 现象：读取文件出现UnicodeDecodeError。
  - 处理：服务层已内置UTF-8/GBK回退策略；必要时调整编码或拆分文件。
- 流式中断
  - 现象：SSE/NDJSON/WebSocket中途断开。
  - 处理：检查代理缓冲设置（X-Accel-Buffering: no），增加心跳间隔或延长超时。
- 任务状态异常
  - 现象：Wiki任务长时间处于indexing/generating。
  - 处理：通过GET /wiki/tasks/{id}查看状态，必要时删除缓存并重试。

章节来源
- [repo.py:23-66](file://api/routers/repo.py#L23-L66)
- [repository.py:18-35](file://api/repository.py#L18-L35)
- [codemap_service.py:152-171](file://api/services/codemap.py#L152-L171)
- [wiki.py:277-319](file://api/routers/wiki.py#L277-L319)

## 结论
本仓库API围绕“仓库准备—代码分析—代码映射—Wiki生成”形成闭环，具备完善的流式输出、缓存与容错机制。通过清晰的Schema与模块化设计，既满足工程可维护性，也兼顾前端体验与性能要求。

[本节为总结性内容，不直接分析具体文件]

## 附录：API端点清单与示例

### 仓库准备与索引
- POST /repo/prepare
  - 描述：预热索引，SSE流式返回进度
  - 请求体：RepoPrepareRequest（见schemas_repo.py）
  - 响应：text/event-stream（progress/done/error）
- GET /repo/index/status
  - 描述：查询索引是否就绪
  - 查询参数：repo_url, type
  - 响应：{"ready": boolean}

示例（概念性）
- 调用POST /repo/prepare，携带repo_url/type/token/provider/model等字段
- 监听SSE事件，直到收到done或error

章节来源
- [repo.py:23-79](file://api/routers/repo.py#L23-L79)
- [schemas_repo.py:1-60](file://api/schemas/repo.py#L1-L60)

### 代码映射（CodeMap）
- WS /ws/codemap
  - 描述：WebSocket流式生成CodeMap（NDJSON）
  - 请求体：CodeMapRequest（见schemas_codemap.py）
  - 响应：NDJSON事件（phase/codemap/done）
- POST /codemap/stream
  - 描述：HTTP回退，NDJSON流式生成CodeMap
  - 请求体：CodeMapRequest
  - 响应：application/x-ndjson
- GET /codemap/file
  - 描述：读取仓库内指定文件内容
  - 查询参数：repo_url, file_path, type
  - 响应：{"file_path": "...", "content": "..."}

示例（概念性）
- 建立WebSocket连接，发送CodeMapRequest，接收NDJSON事件直至done
- 或使用POST /codemap/stream获取NDJSON流

章节来源
- [codemap.py:14-69](file://api/routers/codemap.py#L14-L69)
- [schemas_codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)
- [codemap_service.py:220-308](file://api/services/codemap.py#L220-L308)

### Wiki任务与导出
- POST /wiki/tasks
  - 描述：提交Wiki生成任务（get-or-create）
  - 请求体：WikiTaskRequest（owner/repo/comprehensive等）
  - 响应：WikiTaskSubmitResult（task_id/status/created/joined/from_cache）
- GET /wiki/tasks
  - 描述：列出任务（active/completed/全部）
  - 查询参数：status
  - 响应：WikiTaskSummary列表
- GET /wiki/tasks/{task_id}
  - 描述：查询单个任务状态
  - 响应：WikiTaskStatus
- GET /wiki/tasks/{task_id}/stream
  - 描述：SSE进度流
  - 响应：text/event-stream（progress/done/error）
- POST /export/wiki
  - 描述：导出Wiki为Markdown/JSON
  - 请求体：WikiExportRequest（pages/format等）
  - 响应：文件下载（Content-Disposition）
- GET /local_repo/structure
  - 描述：获取本地仓库文件树与README
  - 查询参数：path
  - 响应：{"file_tree": "...", "readme": "..."}
- GET /api/wiki_cache
  - 描述：读取Wiki缓存
  - 查询参数：owner/repo/repo_type/language
  - 响应：WikiCacheData或null
- DELETE /api/wiki_cache
  - 描述：删除Wiki缓存
  - 查询参数：owner/repo/repo_type/language/authorization_code
  - 响应：成功/失败消息

示例（概念性）
- 提交任务后轮询GET /wiki/tasks/{id}或订阅SSE流
- 完成后调用POST /export/wiki下载Markdown/JSON

章节来源
- [wiki.py:53-94](file://api/routers/wiki.py#L53-L94)
- [wiki.py:97-152](file://api/routers/wiki.py#L97-L152)
- [wiki.py:155-216](file://api/routers/wiki.py#L155-L216)
- [wiki.py:234-319](file://api/routers/wiki.py#L234-L319)