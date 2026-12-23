# Wiki路由

<cite>
**本文引用的文件**   
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/services/wiki/tasks.py](file://api/services/wiki/tasks.py)
- [api/services/wiki/io.py](file://api/services/wiki/io.py)
- [api/services/wiki/content.py](file://api/services/wiki/content.py)
- [api/services/wiki/structure.py](file://api/services/wiki/structure.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
- [src/utils/wikiTask.ts](file://src/utils/wikiTask.ts)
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
7. [性能与并发](#性能与并发)
8. [故障排查](#故障排查)
9. [结论](#结论)
10. [附录：API调用示例](#附录api调用示例)

## 简介
本文件面向Wiki文档生成任务管理的后端实现，聚焦于Wiki路由提供的REST API、任务生命周期管理、并发控制、错误恢复策略以及与wiki服务层的集成。内容涵盖任务创建、状态查询、进度跟踪（SSE）、结果获取与导出，并给出批量处理、增量更新和导出的调用思路。

## 项目结构
Wiki相关代码主要分布在以下模块：
- 路由层：FastAPI路由定义HTTP接口
- 任务注册器与执行器：内存中的任务注册表、并发控制、TTL清理
- 服务层：仓库索引准备、结构解析、页面生成、缓存读写、导出
- 数据模型：Pydantic Schema定义请求/响应/缓存结构
- 前端工具：TypeScript类型与调用约定（字段命名、状态枚举）

```mermaid
graph TB
subgraph "路由层"
R["api/routers/wiki.py"]
end
subgraph "任务与调度"
T["api/services/wiki/tasks.py<br/>WikiTask / TaskRegistry"]
end
subgraph "服务层"
IO["api/services/wiki/io.py<br/>缓存读写/导出"]
CT["api/services/wiki/content.py<br/>引用/链接后处理"]
ST["api/services/wiki/structure.py<br/>结构解析/分支检测"]
end
subgraph "数据模型"
S["api/schemas/wiki.py"]
end
subgraph "前端"
F["src/utils/wikiTask.ts"]
end
R --> T
R --> IO
T --> ST
T --> CT
T --> IO
R --> S
F --> R
```

**图表来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/services/wiki/io.py:1-236](file://api/services/wiki/io.py#L1-L236)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)
- [api/schemas/wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)
- [src/utils/wikiTask.ts:1-59](file://src/utils/wikiTask.ts#L1-L59)

**章节来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)

## 核心组件
- Wiki路由：提供任务提交、列表、单任务状态、SSE流式进度、缓存读取/删除、本地仓库结构、导出等接口
- Wiki任务模型：封装单次Wiki生成的运行时状态、进度、结构与错误信息
- 任务注册表：按仓库键去重、并发信号量限制、TTL自动清理
- 服务层：仓库索引准备、默认分支检测、文件树读取、LLM结构解析、页面生成、缓存落盘、Markdown/JSON导出
- 数据模型：统一的请求/响应/缓存Schema，确保前后端字段一致

**章节来源**
- [api/routers/wiki.py:53-319](file://api/routers/wiki.py#L53-L319)
- [api/services/wiki/tasks.py:73-209](file://api/services/wiki/tasks.py#L73-L209)
- [api/services/wiki/io.py:21-236](file://api/services/wiki/io.py#L21-L236)
- [api/schemas/wiki.py:8-125](file://api/schemas/wiki.py#L8-L125)

## 架构总览
Wiki任务从提交到完成的关键流程如下：
- 提交任务：路由接收请求，委托注册表进行“get-or-create”；若已有活跃任务则加入，若缓存存在则直接返回from_cache
- 任务执行：注册表在信号量下异步执行generate_repo_wiki，依次进入索引、结构确定、页面生成、保存缓存、标记完成
- 进度推送：SSE接口轮询任务状态，直到done或error
- 结果获取：完成后通过缓存读取接口获取最终Wiki结构及页面

```mermaid
sequenceDiagram
participant FE as "前端"
participant RW as "路由层<br/>api/routers/wiki.py"
participant REG as "任务注册表<br/>TaskRegistry"
participant GEN as "生成器<br/>generate_repo_wiki"
participant STR as "结构解析<br/>structure.py"
participant IO as "缓存IO<br/>io.py"
participant CT as "内容后处理<br/>content.py"
FE->>RW : POST /wiki/tasks
RW->>REG : submit(WikiTask, async_func=generate_repo_wiki)
alt 已有活跃任务
REG-->>RW : joined=true
else 缓存已存在
REG-->>RW : from_cache=true
else 新建任务
REG->>GEN : _run(task, func)
GEN->>STR : 读取文件树/README + LLM结构解析
STR-->>GEN : WikiStructureModel
GEN->>CT : 逐页生成+引用/链接后处理
CT-->>GEN : WikiPage[]
GEN->>IO : save_wiki_cache(...)
IO-->>GEN : 成功
GEN-->>REG : 标记COMPLETED
REG-->>RW : created=true
end
RW-->>FE : {task_id,status,...}
FE->>RW : GET /wiki/tasks/{task_id}/stream
loop 每1秒
RW->>REG : get(task_id)
REG-->>RW : WikiTaskStatus
RW-->>FE : event : progress|done|error
end
```

**图表来源**
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)
- [api/services/wiki/tasks.py:161-209](file://api/services/wiki/tasks.py#L161-L209)
- [api/services/wiki/tasks.py:212-265](file://api/services/wiki/tasks.py#L212-L265)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)
- [api/services/wiki/io.py:52-73](file://api/services/wiki/io.py#L52-L73)

## 详细组件分析

### 路由层：Wiki API
- 导出接口：POST /export/wiki，支持markdown/json两种格式，返回下载附件
- 本地仓库结构：GET /local_repo/structure，返回文件树与README
- 缓存读取：GET /api/wiki_cache，按owner/repo/type/language读取缓存
- 缓存删除：DELETE /api/wiki_cache，可选授权码校验
- 已处理项目：GET /api/processed_projects，列出所有缓存项目
- 任务提交：POST /wiki/tasks，返回created/joined/from_cache三种语义
- 任务列表：GET /wiki/tasks，支持active/completed/全部
- 任务状态：GET /wiki/tasks/{task_id}
- SSE进度：GET /wiki/tasks/{task_id}/stream，事件包含progress/done/error

```mermaid
flowchart TD
A["POST /wiki/tasks"] --> B{"是否已有活跃任务?"}
B -- 是 --> C["joined=true"]
B -- 否 --> D{"缓存是否存在?"}
D -- 是 --> E["from_cache=true"]
D -- 否 --> F["创建任务并异步执行"]
F --> G["返回created=true"]
H["GET /wiki/tasks/{id}/stream"] --> I["循环轮询任务状态"]
I --> J{"状态为终端?"}
J -- 是 --> K["event: done/error"]
J -- 否 --> L["event: progress"]
```

**图表来源**
- [api/routers/wiki.py:53-319](file://api/routers/wiki.py#L53-L319)

**章节来源**
- [api/routers/wiki.py:53-319](file://api/routers/wiki.py#L53-L319)

### 任务模型与注册表
- WikiTask：封装请求、状态、进度、当前页面ID、结构、错误、提交时间等
- TaskRegistry：
  - 去重：同一仓库键的活跃任务只保留一个
  - 并发：Semaphore限制同时运行的Wiki任务数
  - TTL：终端任务在指定秒数后自动从注册表移除
  - 提交：优先返回joined或from_cache，否则创建异步任务并记录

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
+to_status()
+to_summary()
}
class TaskRegistry {
-_tasks
-_lock
-_semaphore
+get(id)
+active()
+submit(task, async_func)
-_run(task, func)
-_schedule_remove(task)
}
TaskRegistry --> WikiTask : "持有/调度"
```

**图表来源**
- [api/services/wiki/tasks.py:73-209](file://api/services/wiki/tasks.py#L73-L209)

**章节来源**
- [api/services/wiki/tasks.py:73-209](file://api/services/wiki/tasks.py#L73-L209)

### 任务生命周期与执行流程
- 状态机：PENDING → INDEXING → DETERMINING_STRUCTURE → GENERATING → COMPLETED/FAILED
- 索引阶段：若索引不存在则构建
- 结构阶段：读取文件树与README，调用LLM生成XML结构并解析
- 页面阶段：并发度受WIKI_PAGE_CONCURRENCY控制，单页失败重试WIKI_PAGE_RETRIES次，仍失败则写入错误占位内容
- 保存阶段：将结构与页面写入缓存，token不持久化
- 清理阶段：终端任务在WIKI_TASK_TTL_SECONDS后从注册表移除

```mermaid
stateDiagram-v2
[*] --> PENDING
PENDING --> INDEXING : "开始索引"
INDEXING --> DETERMINING_STRUCTURE : "索引就绪"
DETERMINING_STRUCTURE --> GENERATING : "结构解析完成"
GENERATING --> COMPLETED : "全部页面保存"
GENERATING --> FAILED : "异常捕获"
COMPLETED --> [*]
FAILED --> [*]
```

**图表来源**
- [api/services/wiki/tasks.py:212-265](file://api/services/wiki/tasks.py#L212-L265)

**章节来源**
- [api/services/wiki/tasks.py:212-265](file://api/services/wiki/tasks.py#L212-L265)

### 结构解析与页面生成
- 结构解析：
  - 检测默认分支
  - 遍历文件树并读取README
  - 构造提示词，调用research_chat获取XML
  - 解析XML，严格解析失败时回退正则提取
  - 支持comprehensive模式下的sections/rootSections
- 页面生成：
  - 为每个page构建prompt，调用research_chat流式生成
  - 去除markdown围栏
  - 引用与链接后处理：将空括号引用解析为真实仓库URL，重建“相关文件”details块
  - 并发控制：per-task semaphore限制并发页面数

```mermaid
flowchart TD
S["读取文件树/README"] --> P["构建结构提示词"]
P --> L["LLM输出XML"]
L --> X{"严格XML解析成功?"}
X -- 是 --> W["WikiStructureModel(pages/sections)"]
X -- 否 --> R["正则回退提取"]
R --> W
W --> G["并发生成页面"]
G --> H["去除围栏/后处理引用"]
H --> C["保存缓存"]
```

**图表来源**
- [api/services/wiki/structure.py:21-250](file://api/services/wiki/structure.py#L21-L250)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

**章节来源**
- [api/services/wiki/structure.py:21-250](file://api/services/wiki/structure.py#L21-L250)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

### 缓存与导出
- 缓存路径：基于owner/repo/type/language生成文件名
- 读写：异步读写JSON，失败记录日志
- 列表：扫描缓存目录，解析元数据并转换为WikiTaskSummary
- 导出：支持markdown与json两种格式，附带metadata与页面内容

```mermaid
flowchart TD
A["save_wiki_cache(...)"] --> B["写入wikicache/*.json"]
C["read_wiki_cache(...)"] --> D["读取并反序列化"]
E["list_wiki_cache()"] --> F["扫描目录/解析元数据"]
G["export_wiki(..., format)"] --> H{"format == markdown?"}
H -- 是 --> I["生成Markdown"]
H -- 否 --> J["生成JSON"]
```

**图表来源**
- [api/services/wiki/io.py:21-236](file://api/services/wiki/io.py#L21-L236)

**章节来源**
- [api/services/wiki/io.py:21-236](file://api/services/wiki/io.py#L21-L236)

### 数据模型与前后端契约
- 任务提交/状态/摘要使用snake_case字段，如submitted_at
- 前端TypeScript类型与后端保持一致，避免字段名差异
- WikiTaskStatus扩展了WikiTaskSummary，携带wiki_structure用于前端渲染

**章节来源**
- [api/schemas/wiki.py:8-125](file://api/schemas/wiki.py#L8-L125)
- [src/utils/wikiTask.ts:1-59](file://src/utils/wikiTask.ts#L1-L59)

## 依赖关系分析
- 路由层依赖：
  - schemas：请求/响应模型
  - services.wiki：导出、缓存、任务注册表与生成函数
- 任务层依赖：
  - repository：仓库访问与下载
  - rag：索引存在性检查与准备
  - services.wiki.content/structure：内容后处理与结构解析
  - services.research：LLM聊天管道
- 缓存层依赖：
  - utils：根路径计算
  - schemas：缓存数据结构

```mermaid
graph LR
RW["routers/wiki.py"] --> SCH["schemas/wiki.py"]
RW --> SV["services/wiki/__init__.py"]
SV --> IO["services/wiki/io.py"]
SV --> TA["services/wiki/tasks.py"]
TA --> REPO["repository.py"]
TA --> RAG["rag.py"]
TA --> CT["services/wiki/content.py"]
TA --> ST["services/wiki/structure.py"]
TA --> RS["services/research.py"]
```

**图表来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/__init__.py:1-30](file://api/services/wiki/__init__.py#L1-L30)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)

**章节来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/__init__.py:1-30](file://api/services/wiki/__init__.py#L1-L30)

## 性能与并发
- 并发控制：
  - 全局Wiki任务并发：DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS（默认CPU核数的一半，最小1）
  - 单任务内页面并发：DEEPWIKI_WIKI_PAGE_CONCURRENCY（默认1，可提升吞吐）
- 重试机制：
  - 单页重试次数：DEEPWIKI_WIKI_PAGE_RETRIES（默认2），失败后写入错误占位内容以保证任务完成
- 资源回收：
  - 终端任务TTL：DEEPWIKI_WIKI_TASK_TTL_SECONDS（默认300秒），超时后从注册表移除
- 建议：
  - 高并发场景适当提高页面并发，但需评估LLM/QPS限制
  - 大仓库建议开启结构化解析与排除无关目录/文件以减少输入规模

[本节为通用指导，无需具体文件引用]

## 故障排查
- 常见错误与定位：
  - 任务未找到：GET /wiki/tasks/{id}或SSE返回404，前端应回退到缓存读取
  - 结构解析失败：日志中会打印“Response appears truncated”或“Strict XML parse failed”，系统会尝试正则回退
  - 页面生成失败：重试耗尽后写入错误占位内容，可通过current_page_ids与pages_done观察进度
  - 缓存读写失败：IO异常会被记录，返回None或False，需检查磁盘权限与路径
- 调试建议：
  - 查看日志中的任务key与状态变化
  - 使用SSE流确认当前正在处理的页面ID
  - 导出功能可用于离线验证结构与内容完整性

**章节来源**
- [api/routers/wiki.py:277-319](file://api/routers/wiki.py#L277-L319)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [api/services/wiki/tasks.py:268-312](file://api/services/wiki/tasks.py#L268-L312)
- [api/services/wiki/io.py:52-73](file://api/services/wiki/io.py#L52-L73)

## 结论
Wiki路由提供了完整的任务生命周期管理能力，结合注册表的去重、并发与TTL机制，以及服务层的结构解析、页面生成与缓存导出，实现了稳定可靠的Wiki文档生成流水线。通过SSE流式进度与前后端一致的字段约定，前端能够实时反馈任务状态并在完成后加载结果。合理配置并发与重试参数，可在不同规模仓库上取得良好的吞吐与稳定性。

[本节为总结，无需具体文件引用]

## 附录：API调用示例
以下为典型调用流程与要点（以路径与行为描述为主，不展示具体代码）：
- 提交任务
  - 方法：POST /wiki/tasks
  - 请求体：包含repo_url、type、owner、repo、language、provider、model、excluded/included dirs/files等
  - 响应：{task_id, status, created|joined|from_cache}
  - 说明：若已有活跃任务返回joined；若缓存存在返回from_cache；否则返回created并异步执行
- 查询任务列表
  - 方法：GET /wiki/tasks?status=active|completed
  - 说明：不传status时返回completed优先，随后active
- 查询单个任务状态
  - 方法：GET /wiki/tasks/{task_id}
  - 说明：任务过期后返回404，前端应回退到缓存读取
- 订阅进度流
  - 方法：GET /wiki/tasks/{task_id}/stream
  - 事件：progress（进行中）、done（完成）、error（失败或不可用）
  - 说明：每1秒轮询一次，直到终端事件
- 读取缓存
  - 方法：GET /api/wiki_cache?owner=&repo=&repo_type=&language=
  - 说明：未命中返回200空体，前端据此决定是否触发生成
- 删除缓存
  - 方法：DELETE /api/wiki_cache?owner=&repo=&repo_type=&language=&authorization_code=
  - 说明：启用授权模式时需传入正确授权码
- 导出Wiki
  - 方法：POST /export/wiki
  - 请求体：{repo_url, pages[], format="markdown"|"json"}
  - 响应：下载附件（Content-Disposition含filename与filename*）
- 批量任务处理
  - 思路：对多个仓库并行提交任务（注意MAX_CONCURRENT_WIKI_TASKS限制），分别订阅各自SSE流，汇总进度与结果
- 增量更新
  - 思路：先调用GET /api/wiki_cache判断是否已有缓存；若存在且满足需求则直接使用，否则提交任务重新生成
- 导出功能
  - 思路：从缓存或任务状态中获取pages[]，调用/export/wiki选择markdown或json格式导出

**章节来源**
- [api/routers/wiki.py:53-319](file://api/routers/wiki.py#L53-L319)
- [api/services/wiki/io.py:146-236](file://api/services/wiki/io.py#L146-L236)
- [tests/backend/routers/test_wiki_tasks_api.py:245-279](file://tests/backend/routers/test_wiki_tasks_api.py#L245-L279)
- [tests/backend/services/test_wiki_task.py:159-198](file://tests/backend/services/test_wiki_task.py#L159-L198)