# Wiki任务服务

<cite>
**本文引用的文件**   
- [api/services/wiki/tasks.py](file://api/services/wiki/tasks.py)
- [api/schemas/repo.py](file://api/schemas/repo.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/services/wiki/__init__.py](file://api/services/wiki/__init__.py)
- [tests/backend/routers/test_wiki_tasks_api.py](file://tests/backend/routers/test_wiki_tasks_api.py)
- [tests/backend/services/test_wiki_task.py](file://tests/backend/services/test_wiki_task.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与并发调优](#性能与并发调优)
8. [监控、日志与排障](#监控日志与排障)
9. [结论](#结论)
10. [附录：配置与环境变量](#附录配置与环境变量)

## 简介
Wiki任务服务负责将代码仓库转换为结构化Wiki文档。其核心是一个异步任务状态机，围绕WikiTask对象管理任务生命周期，通过TaskRegistry进行并发控制、去重与缓存命中，并通过SSE接口向前端推送进度。页面生成阶段支持重试与错误占位，保证单个页面失败不影响整体任务完成。

## 项目结构
Wiki任务相关代码主要位于后端API层与服务层：
- API路由：提供提交任务、查询任务列表/详情、SSE流式进度等接口
- 服务层：定义WikiTask模型、任务注册表、状态机驱动函数、页面生成与重试逻辑
- Schema：定义任务请求、提交结果、任务状态枚举、任务摘要/状态响应体
- 测试：覆盖SSE事件、任务失败路径、页面内容清理与引用解析

```mermaid
graph TB
subgraph "API路由"
R1["POST /wiki/tasks"]
R2["GET /wiki/tasks"]
R3["GET /wiki/tasks/{task_id}"]
R4["GET /wiki/tasks/{task_id}/stream"]
end
subgraph "服务层"
T["TaskRegistry<br/>并发/去重/TTL"]
W["WikiTask<br/>运行时状态"]
G["generate_repo_wiki<br/>状态机驱动"]
P["_generate_pages/_generate_page<br/>并发+重试"]
S["_determine_structure<br/>结构推断"]
C["_save<br/>写入缓存"]
end
subgraph "外部依赖"
L["research_chat<br/>LLM流式调用"]
I["prepare_repo_index<br/>索引构建"]
F["repo_index_exist<br/>索引存在性"]
IO["wiki_cache_exists/read/save"]
end
R1 --> T
R2 --> T
R3 --> T
R4 --> T
T --> G
G --> I
G --> F
G --> S
G --> P
P --> L
G --> C
C --> IO
```

**图表来源**
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/services/wiki/tasks.py:73-209](file://api/services/wiki/tasks.py#L73-L209)
- [api/services/wiki/tasks.py:212-406](file://api/services/wiki/tasks.py#L212-L406)

**章节来源**
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/services/wiki/tasks.py:73-209](file://api/services/wiki/tasks.py#L73-L209)
- [api/services/wiki/tasks.py:212-406](file://api/services/wiki/tasks.py#L212-L406)

## 核心组件
- WikiTask：表示一个仓库的Wiki生成任务的内存态，包含请求参数、当前状态、已完成的页数、正在处理的页面ID、结构模型、默认分支、错误信息、提交时间以及内部asyncio.Task句柄。
- TaskRegistry：维护所有活跃任务的字典、互斥锁和信号量；提供提交、获取、删除、列出活跃任务等方法；在任务完成后按TTL延迟清理。
- generate_repo_wiki：驱动任务状态机，依次执行索引构建（可选）、结构推断、页面生成、缓存保存，并在异常时置为失败状态。
- _generate_pages/_generate_page_with_retry/_generate_page：以信号量限制并发，逐页生成并带重试预算；失败页面返回错误占位内容，不中断整个任务。
- SSE流式接口：周期性读取任务状态，输出progress/done/error事件，直到任务进入终态或从注册表移除。

**章节来源**
- [api/services/wiki/tasks.py:73-137](file://api/services/wiki/tasks.py#L73-L137)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/tasks.py:212-406](file://api/services/wiki/tasks.py#L212-L406)
- [api/routers/wiki.py:287-318](file://api/routers/wiki.py#L287-L318)

## 架构总览
Wiki任务服务的总体流程如下：
- 客户端提交Wiki任务，路由层调用TaskRegistry.submit，若已有同仓库活跃任务则加入，若命中缓存则直接返回已完成，否则创建异步任务并登记。
- 任务运行期由generate_repo_wiki推进状态机：必要时构建索引，随后推断结构，再并发生成页面，最后持久化缓存并标记完成。
- 前端通过SSE订阅任务进度，服务端每轮读取任务状态并推送progress事件，遇到终态则发送done或error事件后结束。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "路由层"
participant Registry as "TaskRegistry"
participant Worker as "generate_repo_wiki"
participant Index as "索引/结构/页面生成"
participant Cache as "缓存IO"
participant SSE as "SSE流"
Client->>Router : POST /wiki/tasks
Router->>Registry : submit(WikiTask, async_func)
alt 已有活跃任务
Registry-->>Router : joined
else 命中缓存
Registry-->>Router : from_cache
else 新建任务
Registry->>Worker : asyncio.create_task(_run)
Registry-->>Router : created
end
Worker->>Index : 构建索引(可选)
Worker->>Index : 推断结构
Worker->>Index : 并发生成页面(带重试)
Worker->>Cache : 保存缓存
Worker->>Worker : 状态=COMPLETED
Client->>Router : GET /wiki/tasks/{id}/stream
Router->>Registry : get(id)
loop 轮询
Registry-->>Router : 当前状态
Router->>SSE : event : progress|done|error
end
```

**图表来源**
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/services/wiki/tasks.py:161-209](file://api/services/wiki/tasks.py#L161-L209)
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)

## 详细组件分析

### WikiTask类与状态定义
WikiTask是任务的运行时载体，字段包括：
- request：原始请求
- status：当前状态，初始PENDING
- pages_done/pages_total：进度计数
- current_page_ids：当前正在处理的页面ID集合
- wiki_structure：结构模型
- default_branch：用于生成文件URL的默认分支
- error：错误消息
- submitted_at：提交时间戳
- task：内部asyncio.Task句柄

状态枚举TaskStatus定义了PENDING、INDEXING、DETERMINING_STRUCTURE、GENERATING、COMPLETED、FAILED，并提供is_terminal判断是否终态。

```mermaid
classDiagram
class WikiTask {
+request
+status
+pages_done
+current_page_ids
+wiki_structure
+default_branch
+error
+submitted_at
+task
+repo_key() str
+to_status() WikiTaskStatus
+to_summary() WikiTaskSummary
}
class TaskStatus {
<<enum>>
PENDING
INDEXING
DETERMINING_STRUCTURE
GENERATING
COMPLETED
FAILED
+is_terminal() bool
}
class WikiTaskRequest {
+owner
+repo
+comprehensive
+repo_key() str
}
class WikiTaskSubmitResult {
+task_id
+status
+created
+joined
+from_cache
}
WikiTask --> WikiTaskRequest : "持有"
WikiTask --> TaskStatus : "使用"
WikiTaskSubmitResult --> TaskStatus : "包含"
```

**图表来源**
- [api/services/wiki/tasks.py:73-137](file://api/services/wiki/tasks.py#L73-L137)
- [api/schemas/repo.py:11-50](file://api/schemas/repo.py#L11-L50)
- [api/schemas/repo.py:23-32](file://api/schemas/repo.py#L23-L32)

**章节来源**
- [api/services/wiki/tasks.py:73-137](file://api/services/wiki/tasks.py#L73-L137)
- [api/schemas/repo.py:11-50](file://api/schemas/repo.py#L11-L50)
- [api/schemas/repo.py:23-32](file://api/schemas/repo.py#L23-L32)

### 任务队列管理与并发控制
TaskRegistry维护：
- _tasks：任务字典，键为repo_key
- _lock：异步互斥锁，保护提交与删除
- _semaphore：全局信号量，限制同时运行的Wiki任务数（池大小）

关键方法：
- submit：检查重复任务与缓存命中；若新建则创建异步任务并登记；返回created/joined/from_cache三种语义
- active：过滤出非终态任务
- remove：线程安全地删除任务
- _run：在信号量下执行任务函数，结束后调度TTL清理
- _schedule_remove：基于WIKI_TASK_TTL_SECONDS延迟后删除终态任务

并发策略：
- 全局并发上限由MAX_CONCURRENT_WIKI_TASKS控制，默认取CPU核数的一半（最小1）
- 单任务内页面并发由WIKI_PAGE_CONCURRENCY控制，默认1（顺序），可通过环境变量调整

**章节来源**
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/tasks.py:62-70](file://api/services/wiki/tasks.py#L62-L70)

### 状态机与生命周期
generate_repo_wiki驱动状态机：
- 若索引不存在，设置INDEXING并构建索引
- 设置DETERMINING_STRUCTURE，调用_determine_structure推断结构
- 设置GENERATING，调用_generate_pages生成页面
- 调用_save写入缓存
- 成功时设置为COMPLETED；异常时捕获并设置为FAILED，记录error

```mermaid
flowchart TD
Start(["开始"]) --> CheckIndex{"索引是否存在?"}
CheckIndex --> |否| Indexing["状态=INDEXING<br/>构建索引"]
CheckIndex --> |是| Structure["状态=DETERMINING_STRUCTURE"]
Indexing --> Structure
Structure --> GenPages["状态=GENERATING<br/>生成页面"]
GenPages --> Save["保存缓存"]
Save --> Completed["状态=COMPLETED"]
GenPages -.异常.-> Failed["状态=FAILED<br/>记录error"]
Completed --> End(["结束"])
Failed --> End
```

**图表来源**
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)

**章节来源**
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)

### 页面生成、重试与错误恢复
- _generate_pages：使用信号量限制并发，遍历结构中的每个页面，更新current_page_ids，调用重试包装器，完成后递增pages_done
- _generate_page_with_retry：最多尝试WIKI_PAGE_RETRIES+1次，记录最后一次错误；全部失败时返回错误占位页面，确保任务继续完成
- _generate_page：构造提示词，通过research_chat流式获取内容，去除markdown围栏，并进行内容后处理（如引用解析）

```mermaid
flowchart TD
Enter["_generate_pages(page)"] --> Acquire["获取信号量许可"]
Acquire --> Update["追加current_page_ids"]
Update --> TryRetry{"重试循环"}
TryRetry --> |成功| Done["写入pages[id]"]
TryRetry --> |失败| Log["记录警告日志"]
Log --> NextAttempt{"还有尝试次数?"}
NextAttempt --> |是| TryRetry
NextAttempt --> |否| Placeholder["返回错误占位页面"]
Done --> Release["释放信号量"]
Placeholder --> Release
Release --> Cleanup["移除current_page_ids<br/>pages_done+=1"]
Cleanup --> Exit(["退出"])
```

**图表来源**
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)
- [api/services/wiki/tasks.py:371-406](file://api/services/wiki/tasks.py#L371-L406)

**章节来源**
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)
- [api/services/wiki/tasks.py:371-406](file://api/services/wiki/tasks.py#L371-L406)

### 异步任务调度算法与优先级
- 调度机制：submit中通过asyncio.create_task启动_run，_run在信号量下执行用户提供的async_func（即generate_repo_wiki）
- 优先级排序：当前实现未引入显式优先级队列；任务按提交顺序登记，list接口按submitted_at升序排列活跃任务
- 超时处理：未在任务级实现超时取消；页面级通过重试预算限制失败影响范围
- 重试策略：页面级重试次数由WIKI_PAGE_RETRIES控制，超过预算返回错误占位，避免阻塞整体任务

**章节来源**
- [api/services/wiki/tasks.py:161-209](file://api/services/wiki/tasks.py#L161-L209)
- [api/routers/wiki.py:247-274](file://api/routers/wiki.py#L247-L274)
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)

### 资源分配策略
- 全局并发上限：MAX_CONCURRENT_WIKI_TASKS，默认取CPU核数的一半（最小1）
- 页面并发：WIKI_PAGE_CONCURRENCY，默认1（顺序），可按需提升
- 任务TTL：WIKI_TASK_TTL_SECONDS，终态任务保留一段时间便于查询，之后自动清理

**章节来源**
- [api/services/wiki/tasks.py:62-70](file://api/services/wiki/tasks.py#L62-L70)
- [api/services/wiki/tasks.py:200-206](file://api/services/wiki/tasks.py#L200-L206)

### 错误恢复机制
- 任务级异常：generate_repo_wiki捕获所有异常，设置FAILED并记录error与日志
- 页面级异常：重试预算耗尽后返回错误占位页面，保证任务可完成
- 缓存一致性：保存前断言结构不为空，并从缓存数据中移除token，避免敏感信息泄露

**章节来源**
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)
- [api/services/wiki/tasks.py:242-265](file://api/services/wiki/tasks.py#L242-L265)
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)

### 监控接口与SSE流
- 提交接口：POST /wiki/tasks，返回created/joined/from_cache三种结果
- 列表接口：GET /wiki/tasks，支持active/completed/省略（合并completed与active并按提交时间排序）
- 单任务接口：GET /wiki/tasks/{task_id}，返回WikiTaskStatus；任务被清理后返回404
- SSE接口：GET /wiki/tasks/{task_id}/stream，周期性推送progress事件，终态推送done或error后结束

```mermaid
sequenceDiagram
participant FE as "前端"
participant API as "路由层"
participant REG as "TaskRegistry"
participant TASK as "WikiTask"
FE->>API : GET /wiki/tasks/{id}/stream
API->>REG : get(id)
loop 每秒轮询
REG-->>API : 当前任务
API->>TASK : to_status()
alt COMPLETED
API-->>FE : event : done
else FAILED
API-->>FE : event : error
else 进行中
API-->>FE : event : progress
end
end
```

**图表来源**
- [api/routers/wiki.py:287-318](file://api/routers/wiki.py#L287-L318)

**章节来源**
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [tests/backend/routers/test_wiki_tasks_api.py:245-279](file://tests/backend/routers/test_wiki_tasks_api.py#L245-L279)

## 依赖关系分析
- 路由层依赖服务层的registry、WikiTask、generate_repo_wiki
- 服务层依赖schema中的WikiTaskRequest、TaskStatus、WikiTaskSubmitResult、WikiTaskSummary、WikiTaskStatus
- 服务层依赖RAG与索引模块（prepare_repo_index、repo_index_exist）
- 服务层依赖缓存IO（save_wiki_cache、wiki_cache_exists）
- 服务层依赖logger记录关键节点日志

```mermaid
graph LR
Router["routers/wiki.py"] --> ServiceInit["services/wiki/__init__.py"]
ServiceInit --> Tasks["services/wiki/tasks.py"]
Tasks --> SchemasRepo["schemas/repo.py"]
Tasks --> SchemasWiki["schemas/wiki.py"]
Tasks --> RAG["rag模块"]
Tasks --> IO["wiki缓存IO"]
Tasks --> Logger["logger"]
```

**图表来源**
- [api/routers/wiki.py:1-35](file://api/routers/wiki.py#L1-L35)
- [api/services/wiki/__init__.py:1-30](file://api/services/wiki/__init__.py#L1-L30)
- [api/services/wiki/tasks.py:1-49](file://api/services/wiki/tasks.py#L1-L49)

**章节来源**
- [api/routers/wiki.py:1-35](file://api/routers/wiki.py#L1-L35)
- [api/services/wiki/__init__.py:1-30](file://api/services/wiki/__init__.py#L1-L30)
- [api/services/wiki/tasks.py:1-49](file://api/services/wiki/tasks.py#L1-L49)

## 性能与并发调优
- 全局并发：调整DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS以匹配CPU核数与外部依赖（索引构建、LLM调用）能力
- 页面并发：调整DEEPWIKI_WIKI_PAGE_CONCURRENCY以提升吞吐，但需注意LLM限流与内存占用
- 重试预算：调整DEEPWIKI_WIKI_PAGE_RETRIES平衡稳定性与耗时
- TTL清理：调整DEEPWIKI_WIKI_TASK_TTL_SECONDS控制内存占用与查询窗口
- 缓存命中：充分利用缓存减少重复计算，降低LLM调用与索引构建开销

[本节为通用指导，不直接分析具体文件]

## 监控日志与排障
- 日志记录：
  - 索引构建、结构推断、页面生成、任务完成/失败等关键节点均有info/warning/exception级别日志
  - 页面重试失败会记录警告日志，包含页面ID、尝试次数与错误信息
- 常见问题排查：
  - 任务长时间无进展：检查全局并发上限与页面并发配置，确认LLM服务可用性
  - 页面内容为错误占位：查看重试日志，定位网络或模型返回异常
  - SSE连接提前断开：确认任务是否已被TTL清理，或是否处于终态
  - 404返回：任务已从注册表移除，前端应回退到缓存读取

**章节来源**
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)
- [tests/backend/services/test_wiki_task.py:159-198](file://tests/backend/services/test_wiki_task.py#L159-L198)

## 结论
Wiki任务服务通过WikiTask与TaskRegistry实现了清晰的异步任务状态机与并发控制。页面级重试与错误占位提升了鲁棒性，SSE接口提供了实时进度反馈。通过环境变量可调优并发、重试与TTL策略，结合缓存机制有效降低重复计算成本。建议在部署时根据硬件与外部服务能力合理设置并发与重试参数，并配合日志与SSE监控快速定位问题。

[本节为总结，不直接分析具体文件]

## 附录：配置与环境变量
- DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS：全局Wiki任务并发上限，默认取CPU核数的一半（最小1）
- DEEPWIKI_WIKI_PAGE_CONCURRENCY：单任务内页面生成并发度，默认1（顺序）
- DEEPWIKI_WIKI_PAGE_RETRIES：页面重试次数，默认2
- DEEPWIKI_WIKI_TASK_TTL_SECONDS：终态任务在注册表中保留时长（秒），默认300

**章节来源**
- [api/services/wiki/tasks.py:62-70](file://api/services/wiki/tasks.py#L62-L70)