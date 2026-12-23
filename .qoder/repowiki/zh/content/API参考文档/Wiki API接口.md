# Wiki API接口

<cite>
**本文引用的文件**   
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
- [api/schemas/repo.py](file://api/schemas/repo.py)
- [api/services/wiki/tasks.py](file://api/services/wiki/tasks.py)
- [api/services/wiki/__init__.py](file://api/services/wiki/__init__.py)
- [src/app/api/wiki/tasks/route.ts](file://src/app/api/wiki/tasks/route.ts)
- [src/app/api/wiki/tasks/[task_id]/route.ts](file://src/app/api/wiki/tasks/[task_id]/route.ts)
- [src/utils/wikiTask.ts](file://src/utils/wikiTask.ts)
- [tests/backend/routers/test_wiki_tasks_api.py](file://tests/backend/routers/test_wiki_tasks_api.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与并发](#性能与并发)
8. [故障排查](#故障排查)
9. [结论](#结论)
10. [附录：API参考](#附录api参考)

## 简介
本文件为 deepwiki-open 的 Wiki API 接口文档，聚焦 Wiki 任务管理相关的 RESTful 端点，包括任务创建、状态查询、流式进度、缓存读取/删除、仓库结构获取与导出等。文档涵盖 HTTP 方法、URL 模式、请求参数、响应格式、错误处理、Wiki 任务状态机、并发控制机制、缓存策略、认证与权限、速率限制说明，以及前端代理层与客户端调用示例和最佳实践。

## 项目结构
后端 FastAPI 路由位于 api/routers/wiki.py，数据模型在 api/schemas/wiki.py 与 api/schemas/repo.py，任务调度与状态机实现在 api/services/wiki/tasks.py。Next.js 前端通过 src/app/api/wiki 下的路由将请求转发到后端服务。

```mermaid
graph TB
subgraph "前端(Next.js)"
FE_TASKS["/api/wiki/tasks<br/>POST/GET"]
FE_TASK_ID["/api/wiki/tasks/:task_id<br/>GET"]
end
subgraph "后端(FastAPI)"
RWIKI["/wiki/tasks<br/>POST/GET"]
RSTATUS["/wiki/tasks/:task_id<br/>GET"]
RSTREAM["/wiki/tasks/:task_id/stream<br/>GET"]
RCACHE["/api/wiki_cache<br/>GET/DELETE"]
RPROJECTS["/api/processed_projects<br/>GET"]
RESTRUCT["/local_repo/structure<br/>GET"]
REEXPORT["/export/wiki<br/>POST"]
end
FE_TASKS --> RWIKI
FE_TASK_ID --> RSTATUS
FE_TASK_ID -.-> RSTREAM
RWIKI --> TASKS["services/wiki/tasks.py<br/>TaskRegistry + WikiTask"]
RSTATUS --> TASKS
RSTREAM --> TASKS
RCACHE --> IO["services/wiki/io.py"]
RPROJECTS --> IO
RESTRUCT --> FS["文件系统"]
REEXPORT --> IO
```

图表来源
- [api/routers/wiki.py:53-318](file://api/routers/wiki.py#L53-L318)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [src/app/api/wiki/tasks/route.ts:1-41](file://src/app/api/wiki/tasks/route.ts#L1-L41)
- [src/app/api/wiki/tasks/[task_id]/route.ts:1-27](file://src/app/api/wiki/tasks/[task_id]/route.ts#L1-L27)

章节来源
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [src/app/api/wiki/tasks/route.ts:1-41](file://src/app/api/wiki/tasks/route.ts#L1-L41)
- [src/app/api/wiki/tasks/[task_id]/route.ts:1-27](file://src/app/api/wiki/tasks/[task_id]/route.ts#L1-L27)

## 核心组件
- Wiki 任务模型与状态机
  - WikiTask：封装一次 Wiki 生成任务的运行时状态（状态、进度、当前页、结构、错误、提交时间等）。
  - TaskRegistry：内存中的任务注册表，提供 get/active/remove/submit 能力，并实现并发信号量与终端任务 TTL 清理。
  - generate_repo_wiki：驱动任务从索引构建、结构确定、页面生成到保存缓存的完整流程。
- 路由层
  - /wiki/tasks：提交任务（get-or-create）、列出任务（支持 active/completed）。
  - /wiki/tasks/{task_id}：查询单个任务状态（包含 wiki_structure）。
  - /wiki/tasks/{task_id}/stream：SSE 流式推送 progress/done/error。
  - /api/wiki_cache：读取/删除 Wiki 缓存。
  - /api/processed_projects：列出已处理的仓库缓存条目。
  - /local_repo/structure：返回本地仓库的文件树与 README。
  - /export/wiki：导出 Markdown 或 JSON。
- 前端代理
  - Next.js 路由将 /api/wiki/* 请求转发至后端 SERVER_BASE_URL（默认 http://localhost:8001）。
- 客户端工具
  - submitWikiTask、listWikiTasks、getWikiTask、subscribeWikiTask 等函数封装了提交、列表、单条查询与 SSE 订阅逻辑。

章节来源
- [api/services/wiki/tasks.py:73-209](file://api/services/wiki/tasks.py#L73-L209)
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [src/utils/wikiTask.ts:97-189](file://src/utils/wikiTask.ts#L97-L189)

## 架构总览
后端以 FastAPI 暴露 REST/SSE 接口；任务执行由异步协程驱动，使用 asyncio.Semaphore 控制并发度；结果写入本地 wikicache 目录；前端通过 Next.js 代理访问后端，避免跨域问题。

```mermaid
sequenceDiagram
participant Client as "浏览器"
participant FE as "Next.js 代理"
participant API as "FastAPI 路由"
participant REG as "TaskRegistry"
participant GEN as "generate_repo_wiki"
participant IO as "Wiki Cache IO"
Client->>FE : POST /api/wiki/tasks
FE->>API : POST /wiki/tasks
API->>REG : submit(WikiTask, async_func=generate_repo_wiki)
alt 已有活跃任务
REG-->>API : joined=true
else 命中缓存
REG-->>API : from_cache=true
else 新建任务
REG->>GEN : _run()
GEN->>IO : save_wiki_cache(...)
GEN-->>REG : 完成/失败
REG-->>API : created=true
end
API-->>FE : {task_id,status,...}
FE-->>Client : JSON
Client->>FE : GET /api/wiki/tasks/ : id/stream
FE->>API : GET /wiki/tasks/ : id/stream
API->>REG : get(task_id)
loop 直到 done/error
API-->>FE : event : progress|done|error
FE-->>Client : SSE frames
end
```

图表来源
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/services/wiki/tasks.py:161-209](file://api/services/wiki/tasks.py#L161-L209)
- [src/app/api/wiki/tasks/route.ts:13-27](file://src/app/api/wiki/tasks/route.ts#L13-L27)
- [src/app/api/wiki/tasks/[task_id]/route.ts:5-26](file://src/app/api/wiki/tasks/[task_id]/route.ts#L5-L26)

## 详细组件分析

### 任务提交与去重（POST /wiki/tasks）
- 行为
  - 若同一仓库存在未结束的任务，则加入该任务（joined=true）。
  - 若缓存已存在对应语言的结果，直接返回 from_cache=true。
  - 否则创建新任务，返回 created=true。
- 请求体字段
  - owner、repo、type、repo_url、language、provider、model、comprehensive、excluded/included dirs/files 等（继承自 RepoRequestBase）。
- 响应
  - task_id、status、created/joined/from_cache 标志位。
- 并发与幂等
  - 基于 repo_key 去重；同一仓库不会重复创建后台任务。

章节来源
- [api/routers/wiki.py:234-244](file://api/routers/wiki.py#L234-L244)
- [api/services/wiki/tasks.py:161-190](file://api/services/wiki/tasks.py#L161-L190)
- [api/schemas/repo.py:11-21](file://api/schemas/repo.py#L11-L21)

### 任务列表（GET /wiki/tasks）
- 查询参数
  - status：active | completed | 省略（默认返回 completed 优先，再追加 active）。
- 响应
  - 列表项为 WikiTaskSummary（不含 wiki_structure），包含 id、owner、repo、repo_type、language、status、pages_done、pages_total、current_page_ids、error、submitted_at、name。

章节来源
- [api/routers/wiki.py:247-274](file://api/routers/wiki.py#L247-L274)
- [api/schemas/wiki.py:93-121](file://api/schemas/wiki.py#L93-L121)

### 任务详情（GET /wiki/tasks/{task_id}）
- 行为
  - 返回 WikiTaskStatus（包含可选 wiki_structure）。
  - 任务不存在时返回 404。
- 用途
  - 轮询任务进度与最终结果。

章节来源
- [api/routers/wiki.py:277-284](file://api/routers/wiki.py#L277-L284)
- [api/schemas/wiki.py:123-125](file://api/schemas/wiki.py#L123-L125)

### 流式进度（GET /wiki/tasks/{task_id}/stream）
- 协议
  - SSE（text/event-stream），事件名：progress、done、error。
  - 当任务不存在时立即返回 404。
- 终止条件
  - 任务进入 terminal 状态（completed/failed）后发送最后一个事件并关闭连接。
- 前端集成
  - 使用 EventSource 监听事件，解析 data JSON，区分连接级 error 与服务端 event: error。

章节来源
- [api/routers/wiki.py:287-318](file://api/routers/wiki.py#L287-L318)
- [src/utils/wikiTask.ts:139-189](file://src/utils/wikiTask.ts#L139-L189)

### 缓存读取与删除（GET/DELETE /api/wiki_cache）
- 读取
  - 参数：owner、repo、repo_type、language。
  - 未命中返回 200 + null（前端约定）。
- 删除
  - 支持可选 authorization_code 校验（受 WIKI_AUTH_MODE/WIKI_AUTH_CODE 控制）。
  - 成功返回消息体；未找到返回 404。

章节来源
- [api/routers/wiki.py:155-216](file://api/routers/wiki.py#L155-L216)

### 已处理项目列表（GET /api/processed_projects）
- 返回服务器缓存目录中所有已处理项目的摘要信息（owner、repo、repo_type、language、submittedAt 等）。

章节来源
- [api/routers/wiki.py:219-231](file://api/routers/wiki.py#L219-L231)

### 本地仓库结构（GET /local_repo/structure）
- 参数：path（必填）。
- 返回：file_tree（字符串）、readme（字符串）。
- 错误：路径无效返回 404；内部异常返回 500。

章节来源
- [api/routers/wiki.py:97-152](file://api/routers/wiki.py#L97-L152)

### 导出（POST /export/wiki）
- 请求体：repo_url、pages、format（markdown/json）。
- 响应：下载文件（Markdown 或 JSON），Content-Disposition 含文件名。

章节来源
- [api/routers/wiki.py:53-94](file://api/routers/wiki.py#L53-L94)
- [api/schemas/wiki.py:71-81](file://api/schemas/wiki.py#L71-L81)

### 任务状态机与工作流程
- 状态枚举
  - pending → indexing → determining_structure → generating → completed/failed。
- 关键阶段
  - 索引：若索引不存在则构建（prepare_repo_index）。
  - 结构：读取文件树与 README，调用 LLM 生成 Wiki 结构。
  - 页面：并发受限地逐页生成内容，失败重试，最终写入缓存。
- 并发控制
  - 全局并发：MAX_CONCURRENT_WIKI_TASKS（环境变量 DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS）。
  - 页面并发：WIKI_PAGE_CONCURRENCY（DEEPWIKI_WIKI_PAGE_CONCURRENCY）。
  - 每页重试：WIKI_PAGE_RETRIES（DEEPWIKI_WIKI_PAGE_RETRIES）。
- 生命周期
  - 终端任务在 WIKI_TASK_TTL_SECONDS（DEEPWIKI_WIKI_TASK_TTL_SECONDS）后从注册表移除。

```mermaid
flowchart TD
Start(["开始"]) --> CheckIndex{"索引是否存在?"}
CheckIndex --> |否| Indexing["INDEXING<br/>准备索引"]
CheckIndex --> |是| Structure["DETERMINING_STRUCTURE<br/>解析仓库结构"]
Indexing --> Structure
Structure --> Generate["GENERATING<br/>并发生成页面"]
Generate --> Save["保存缓存"]
Save --> Completed["COMPLETED"]
Generate --> Failed["FAILED<br/>记录错误"]
Completed --> End(["结束"])
Failed --> End
```

图表来源
- [api/services/wiki/tasks.py:212-240](file://api/services/wiki/tasks.py#L212-L240)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)
- [api/services/wiki/tasks.py:315-358](file://api/services/wiki/tasks.py#L315-L358)

章节来源
- [api/services/wiki/tasks.py:52-71](file://api/services/wiki/tasks.py#L52-L71)
- [api/services/wiki/tasks.py:212-240](file://api/services/wiki/tasks.py#L212-L240)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

### 认证、权限与速率限制
- 认证
  - 删除缓存接口支持可选 authorization_code 校验，受配置开关 WIKI_AUTH_MODE 与密钥 WIKI_AUTH_CODE 控制。
- 权限
  - 除上述可选鉴权外，其余接口未强制鉴权。
- 速率限制
  - 代码库未内置限流器；如需限流，建议在网关/反向代理层实现。

章节来源
- [api/routers/wiki.py:180-216](file://api/routers/wiki.py#L180-L216)

### 前端代理与客户端指南
- 代理层
  - Next.js 路由将 /api/wiki/* 转发到后端 SERVER_BASE_URL（默认 http://localhost:8001）。
  - 对后端错误进行包装并返回 502。
- 客户端工具
  - submitWikiTask：提交任务，自动清理空值字段。
  - listWikiTasks：支持按 status 过滤。
  - getWikiTask：404 时返回 null（便于回退到缓存）。
  - subscribeWikiTask：基于 EventSource 订阅 SSE，区分服务端 event: error 与连接级 error。

章节来源
- [src/app/api/wiki/tasks/route.ts:1-41](file://src/app/api/wiki/tasks/route.ts#L1-L41)
- [src/app/api/wiki/tasks/[task_id]/route.ts:1-27](file://src/app/api/wiki/tasks/[task_id]/route.ts#L1-L27)
- [src/utils/wikiTask.ts:97-189](file://src/utils/wikiTask.ts#L97-L189)

## 依赖关系分析
- 路由依赖
  - routers/wiki.py 依赖 schemas、services.wiki（io、tasks）、config、logger。
- 任务服务依赖
  - tasks.py 依赖 repository、rag、research、content、structure、prompts、schemas、utils。
- 前端依赖
  - route.ts 仅做代理转发；wikiTask.ts 定义类型与调用封装。

```mermaid
graph LR
RW["routers/wiki.py"] --> SC["schemas/wiki.py"]
RW --> SR["schemas/repo.py"]
RW --> ST["services/wiki/tasks.py"]
RW --> SI["services/wiki/io.py"]
ST --> REPO["repository.py"]
ST --> RAG["rag/pipeline.py"]
ST --> RES["services/research.py"]
ST --> CT["services/wiki/content.py"]
ST --> STR["services/wiki/structure.py"]
ST --> PR["services/wiki/prompts.py"]
FE["src/app/api/wiki/tasks/route.ts"] --> RW
FE2["src/app/api/wiki/tasks/[task_id]/route.ts"] --> RW
CL["src/utils/wikiTask.ts"] --> FE
```

图表来源
- [api/routers/wiki.py:1-34](file://api/routers/wiki.py#L1-L34)
- [api/services/wiki/tasks.py:1-49](file://api/services/wiki/tasks.py#L1-L49)
- [src/app/api/wiki/tasks/route.ts:1-41](file://src/app/api/wiki/tasks/route.ts#L1-L41)
- [src/app/api/wiki/tasks/[task_id]/route.ts:1-27](file://src/app/api/wiki/tasks/[task_id]/route.ts#L1-L27)
- [src/utils/wikiTask.ts:1-189](file://src/utils/wikiTask.ts#L1-L189)

章节来源
- [api/routers/wiki.py:1-34](file://api/routers/wiki.py#L1-L34)
- [api/services/wiki/tasks.py:1-49](file://api/services/wiki/tasks.py#L1-L49)

## 性能与并发
- 并发上限
  - 全局 Wiki 任务并发：DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS（默认 CPU 核数的一半，最小 1）。
  - 页面并发：DEEPWIKI_WIKI_PAGE_CONCURRENCY（默认 1，可提升吞吐但增加资源占用）。
- 重试策略
  - 每页失败重试次数：DEEPWIKI_WIKI_PAGE_RETRIES（默认 2）。
- 任务驻留
  - 终端任务保留时长：DEEPWIKI_WIKI_TASK_TTL_SECONDS（默认 300s），之后从内存移除。
- 建议
  - 根据机器资源调整页面并发与全局并发。
  - 大仓库建议提高索引预热命中率，减少重复构建。
  - 合理设置 TTL，平衡实时性与内存占用。

章节来源
- [api/services/wiki/tasks.py:52-71](file://api/services/wiki/tasks.py#L52-L71)
- [api/services/wiki/tasks.py:192-209](file://api/services/wiki/tasks.py#L192-L209)

## 故障排查
- 常见问题
  - 404：任务不存在（GET /wiki/tasks/{task_id} 或 stream）。
  - 401：删除缓存时 authorization_code 不匹配或为空（启用鉴权时）。
  - 500：本地仓库处理异常、缓存读写失败等。
- 调试要点
  - 检查日志输出（logger 记录任务各阶段）。
  - 确认缓存目录与权限。
  - 验证环境变量（并发、TTL、重试等）。
  - 前端代理错误会返回 502，需检查后端可达性。

章节来源
- [api/routers/wiki.py:180-216](file://api/routers/wiki.py#L180-L216)
- [api/routers/wiki.py:97-152](file://api/routers/wiki.py#L97-L152)
- [src/app/api/wiki/tasks/route.ts:23-26](file://src/app/api/wiki/tasks/route.ts#L23-L26)
- [src/app/api/wiki/tasks/[task_id]/route.ts:19-25](file://src/app/api/wiki/tasks/[task_id]/route.ts#L19-L25)

## 结论
Wiki API 提供了完整的任务生命周期管理能力：提交即去重、缓存命中直返、SSE 实时进度、结构化状态查询与缓存操作。通过环境变量精细控制并发与重试，结合前端代理与客户端工具，形成端到端的 Wiki 生成工作流。生产环境建议配合网关层实现鉴权与限流，并根据负载调优并发与 TTL。

## 附录：API参考

### 通用
- 基础路径
  - 后端：/wiki、/api
  - 前端代理：/api/wiki（转发到后端）
- 内容类型
  - application/json（JSON 接口）
  - text/markdown、application/json（导出）
  - text/event-stream（SSE）

### 任务相关
- POST /wiki/tasks
  - 功能：提交 Wiki 生成任务（get-or-create）。
  - 请求体：owner、repo、type、repo_url、language、provider、model、comprehensive、excluded/included dirs/files。
  - 响应：{task_id, status, created, joined, from_cache}。
  - 错误：无特殊业务错误码。
- GET /wiki/tasks
  - 查询参数：status=active|completed|省略。
  - 响应：WikiTaskSummary[]。
- GET /wiki/tasks/{task_id}
  - 响应：WikiTaskStatus（含 wiki_structure）。
  - 错误：404 任务不存在。
- GET /wiki/tasks/{task_id}/stream
  - 协议：SSE（event: progress|done|error）。
  - 错误：404 任务不存在。

章节来源
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/schemas/wiki.py:93-125](file://api/schemas/wiki.py#L93-L125)
- [api/schemas/repo.py:11-51](file://api/schemas/repo.py#L11-L51)

### 缓存与项目
- GET /api/wiki_cache
  - 参数：owner、repo、repo_type、language。
  - 响应：WikiCacheData 或 null（未命中）。
- DELETE /api/wiki_cache
  - 参数：owner、repo、repo_type、language、authorization_code（可选）。
  - 响应：成功消息或 404/401。
- GET /api/processed_projects
  - 响应：ProcessedProjectEntry[]。

章节来源
- [api/routers/wiki.py:155-231](file://api/routers/wiki.py#L155-L231)

### 仓库结构与导出
- GET /local_repo/structure
  - 参数：path（必填）。
  - 响应：{file_tree, readme}。
  - 错误：404/500。
- POST /export/wiki
  - 请求体：{repo_url, pages, format}。
  - 响应：下载文件（Markdown/JSON）。

章节来源
- [api/routers/wiki.py:53-94](file://api/routers/wiki.py#L53-L94)
- [api/routers/wiki.py:97-152](file://api/routers/wiki.py#L97-L152)

### 前端代理
- GET/POST /api/wiki/tasks
  - 转发到后端 /wiki/tasks。
  - 错误包装为 502。
- GET /api/wiki/tasks/:task_id
  - 转发到后端 /wiki/tasks/:task_id。
  - 错误包装为 502。

章节来源
- [src/app/api/wiki/tasks/route.ts:1-41](file://src/app/api/wiki/tasks/route.ts#L1-L41)
- [src/app/api/wiki/tasks/[task_id]/route.ts:1-27](file://src/app/api/wiki/tasks/[task_id]/route.ts#L1-L27)

### 客户端调用示例（步骤）
- 创建任务
  - 调用 submitWikiTask({repo_url, type, owner, repo, language, ...})。
  - 处理返回的 task_id 与状态。
- 订阅进度
  - 调用 subscribeWikiTask(task_id, handlers)，监听 onProgress/onDone/onError。
- 查询任务
  - 调用 getWikiTask(task_id)，404 时回退到缓存读取。
- 列出任务
  - 调用 listWikiTasks(status?) 展示首页列表。

章节来源
- [src/utils/wikiTask.ts:97-189](file://src/utils/wikiTask.ts#L97-L189)

### 测试用例参考
- 提交后轮询至完成、重复提交加入、列表与未知任务、SSE 事件序列、失败错误传播等场景均有覆盖。

章节来源
- [tests/backend/routers/test_wiki_tasks_api.py:57-280](file://tests/backend/routers/test_wiki_tasks_api.py#L57-L280)