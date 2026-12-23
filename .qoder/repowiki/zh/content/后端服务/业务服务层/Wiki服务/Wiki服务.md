# Wiki服务

<cite>
**本文档引用的文件**
- [api/services/wiki/content.py](file://api/services/wiki/content.py)
- [api/services/wiki/structure.py](file://api/services/wiki/structure.py)
- [api/services/wiki/tasks.py](file://api/services/wiki/tasks.py)
- [api/services/wiki/io.py](file://api/services/wiki/io.py)
- [api/services/wiki/prompts.py](file://api/services/wiki/prompts.py)
- [api/services/wiki/__init__.py](file://api/services/wiki/__init__.py)
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
- [api/schemas/repo.py](file://api/schemas/repo.py)
</cite>

## 目录

1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与并发特性](#性能与并发特性)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：API接口规范与数据模型](#附录api接口规范与数据模型)

## 简介

Wiki服务负责将代码仓库自动转换为结构化、可导航的Wiki文档。它通过“结构解析—页面生成—内容后处理—缓存持久化—导出”的流水线，结合异步任务管理、并发控制、重试机制和SSE进度流，为前端提供稳定、可观测的Wiki生成能力。

该服务包含以下关键能力：

- **内容服务**：对LLM输出的Markdown进行引用链接规范化、来源文件列表重建、行号锚点适配等后处理。
- **结构服务**：读取本地仓库文件树与README，调用大模型输出XML结构，并健壮地解析为Wiki结构模型。
- **任务服务**：维护任务状态机、注册表、并发信号量、TTL清理、分页重试与错误占位策略。
- **IO服务**：实现Wiki缓存读写、删除、扫描、导出（JSON/Markdown）以及进程内任务摘要。
- **提示词服务**：提供页面生成与结构生成的提示词模板，确保前后端行为一致。

## 项目结构

Wiki相关代码主要位于`api/services/wiki`，对外暴露的HTTP路由在`api/routers/wiki.py`，数据模型定义在`api/schemas`中。

```mermaid
graph TB
Router["HTTP路由<br/>api/routers/wiki.py"] --> Registry["任务注册表<br/>TaskRegistry"]
Router --> IO["IO与缓存<br/>io.py"]
Registry --> Task["任务执行器<br/>generate_repo_wiki"]
Task --> Structure["结构解析<br/>structure.py"]
Task --> Prompts["提示词构建<br/>prompts.py"]
Task --> Content["内容后处理<br/>content.py"]
Task --> IO
IO --> Cache["磁盘缓存<br/>wikicache/*.json"]
```

**图表来源**
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/io.py:21-143](file://api/services/wiki/io.py#L21-L143)

**章节来源**
- [api/services/wiki/__init__.py:1-31](file://api/services/wiki/__init__.py#L1-L31)
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)

## 核心组件

### 内容服务：引用链接与来源块标准化

内容服务负责把LLM可能产生的多种“空括号引用”形式统一为真实仓库链接，并重建“相关来源文件”折叠区块。它支持GitHub、GitLab、BitBucket及本地仓库的不同URL与行号锚点格式。

关键职责：

- 生成仓库相对路径对应的Web URL。
- 规范化`[path:line]()`、`[Sources: path:line]()`等引用形式。
- 重建`<details>`来源文件列表。
- 剥离冗余空括号。

**章节来源**
- [api/services/wiki/content.py:15-168](file://api/services/wiki/content.py#L15-L168)

### 结构服务：仓库结构与XML解析

结构服务从本地克隆仓库读取文件树与README，调用大模型生成XML结构描述，再将其解析为`WikiStructureModel`。解析过程具备强容错性：

- 去除Markdown围栏。
- 修复非法`&`字符。
- 优先使用严格XML解析，失败时回退到正则提取。
- 支持截断响应，尽量恢复完整`<page>`与`<section>`块。

**章节来源**
- [api/services/wiki/structure.py:21-250](file://api/services/wiki/structure.py#L21-L250)

### 任务服务：状态机、并发与重试

任务服务是Wiki流水线的编排中心。它维护一个进程内任务注册表，提供提交、去重、缓存命中、并发限制、TTL清理、分页重试与错误占位等能力。

核心设计：

- `WikiTask`表示单个仓库的运行时状态。
- `TaskRegistry`提供锁保护、信号量限流、重复提交合并与过期清理。
- `generate_repo_wiki`驱动状态机：索引→结构确定→页面生成→保存→完成。
- 每页生成带重试预算，失败时返回错误占位页面，保证整体任务不中断。

**章节来源**
- [api/services/wiki/tasks.py:52-209](file://api/services/wiki/tasks.py#L52-L209)
- [api/services/wiki/tasks.py:212-407](file://api/services/wiki/tasks.py#L212-L407)

### IO服务：缓存、导出与项目列表

IO服务负责Wiki数据的持久化与导出：

- 按`repo_type_owner_repo_language`命名规则生成缓存文件。
- 提供存在性检查、读取、保存、删除、扫描。
- 导出支持JSON与Markdown两种格式。
- 列出已处理项目并按时间倒序排序。

**章节来源**
- [api/services/wiki/io.py:21-236](file://api/services/wiki/io.py#L21-L236)

### 提示词服务：页面与结构模板

提示词服务提供页面生成与结构生成的提示词模板，确保后端与大模型交互的输出格式与前端保持一致。

- 页面提示词要求首行为来源文件折叠块，强调Mermaid图、表格、源码片段与精确引用。
- 结构提示词支持“综合”与“精简”两种模式，输出XML结构。

**章节来源**
- [api/services/wiki/prompts.py:1-261](file://api/services/wiki/prompts.py#L1-L261)

## 架构总览

下图展示Wiki服务的端到端流程：前端提交任务→路由层进入任务注册表→任务执行器协调结构解析、页面生成、内容后处理与缓存保存→SSE推送进度→导出或查询缓存。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "路由层<br/>routers/wiki.py"
participant Registry as "任务注册表<br/>TaskRegistry"
participant Task as "任务执行器<br/>generate_repo_wiki"
participant Structure as "结构解析<br/>structure.py"
participant Prompts as "提示词<br/>prompts.py"
participant Content as "内容后处理<br/>content.py"
participant IO as "IO与缓存<br/>io.py"
Client->>Router : POST /wiki/tasks
Router->>Registry : submit(WikiTask, generate_repo_wiki)
Registry-->>Router : WikiTaskSubmitResult
Router-->>Client : task_id + status
Registry->>Task : _run()
Task->>Task : 索引(若不存在)
Task->>Structure : 读取文件树+README
Structure->>Prompts : build_structure_prompt()
Structure-->>Task : WikiStructureModel
Task->>Content : post_process_wiki_content()
Task->>IO : save_wiki_cache()
Task-->>Registry : 完成或失败
Client->>Router : GET /wiki/tasks/{task_id}/stream
Router-->>Client : SSE progress/done/error
```

**图表来源**
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)
- [api/services/wiki/tasks.py:212-265](file://api/services/wiki/tasks.py#L212-L265)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)
- [api/services/wiki/io.py:52-73](file://api/services/wiki/io.py#L52-L73)

## 详细组件分析

### 任务状态机与生命周期

任务状态机定义了从待处理到完成的完整生命周期，并在异常时转入失败状态。

```mermaid
stateDiagram-v2
[*] --> PENDING
PENDING --> INDEXING : "开始索引"
INDEXING --> DETERMINING_STRUCTURE : "索引就绪"
DETERMINING_STRUCTURE --> GENERATING : "结构解析完成"
GENERATING --> COMPLETED : "所有页面生成成功"
GENERATING --> FAILED : "异常或重试耗尽"
COMPLETED --> [*]
FAILED --> [*]
```

**图表来源**
- [api/schemas/repo.py:23-33](file://api/schemas/repo.py#L23-L33)
- [api/services/wiki/tasks.py:212-240](file://api/services/wiki/tasks.py#L212-L240)

#### 状态说明

| 状态 | 含义 | 触发条件 |
|---|---|---|
| `pending` | 任务已创建但未开始 | 提交后立即设置 |
| `indexing` | 正在构建向量索引 | 索引不存在时 |
| `determining_structure` | 正在解析仓库结构 | 索引就绪后 |
| `generating` | 正在生成页面 | 结构解析完成后 |
| `completed` | 全部页面生成成功并保存 | 所有页面完成且缓存写入成功 |
| `failed` | 任务异常或重试耗尽 | 任何阶段抛出异常 |

**章节来源**
- [api/schemas/repo.py:23-33](file://api/schemas/repo.py#L23-L33)
- [api/services/wiki/tasks.py:212-240](file://api/services/wiki/tasks.py#L212-L240)

### 并发执行控制

任务注册表使用两个级别的并发控制：

- **仓库级并发**：由`asyncio.Semaphore`限制同时运行的Wiki任务数量，默认取CPU核数的一半，最小为1。
- **页面级并发**：由`WIKI_PAGE_CONCURRENCY`控制单任务内并行生成页面的数量，当前默认值为1，即串行生成以保证稳定性。

此外，任务完成后会调度延迟清理，超过TTL仍未被访问的终端任务会被移除。

```mermaid
flowchart TD
Start["提交任务"] --> CheckActive{"是否存在活跃任务?"}
CheckActive --> |是| Join["加入已有任务"]
CheckActive --> |否| CheckCache{"缓存是否命中?"}
CheckCache --> |是| FromCache["返回from_cache"]
CheckCache --> |否| AcquireSem["获取仓库级信号量"]
AcquireSem --> RunTask["执行generate_repo_wiki"]
RunTask --> SaveCache["保存缓存"]
SaveCache --> ScheduleRemove["调度TTL清理"]
ScheduleRemove --> End["结束"]
Join --> End
FromCache --> End
```

**图表来源**
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

**章节来源**
- [api/services/wiki/tasks.py:52-71](file://api/services/wiki/tasks.py#L52-L71)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

### 缓存策略与增量更新

缓存键由`repo_type`、`owner`、`repo`、`language`共同决定，文件名形如`deepwiki_cache_{repo_type}_{owner}_{repo}_{language}.json`。

- **缓存命中**：提交任务时若缓存存在，直接返回`from_cache=true`，避免重复生成。
- **缓存写入**：任务完成后将结构、页面、仓库信息与提供者/模型元数据一并保存。
- **缓存读取**：提供只读接口，未命中时返回空响应供前端降级。
- **缓存删除**：支持按参数删除指定缓存。
- **增量更新**：当前实现以“全量替换”为主；若需增量，可在`_save`前比较结构差异并仅重新生成变更页面。

```mermaid
flowchart TD
Submit["提交任务"] --> Exists{"缓存存在?"}
Exists --> |是| ReturnCache["返回from_cache"]
Exists --> |否| Generate["生成结构与页面"]
Generate --> Save["写入缓存"]
Save --> Success["任务完成"]
ReturnCache --> Success
```

**图表来源**
- [api/services/wiki/io.py:26-73](file://api/services/wiki/io.py#L26-L73)
- [api/services/wiki/tasks.py:176-190](file://api/services/wiki/tasks.py#L176-L190)
- [api/services/wiki/tasks.py:242-265](file://api/services/wiki/tasks.py#L242-L265)

**章节来源**
- [api/services/wiki/io.py:21-143](file://api/services/wiki/io.py#L21-L143)
- [api/services/wiki/tasks.py:176-190](file://api/services/wiki/tasks.py#L176-L190)

### 内容后处理算法

内容后处理按顺序执行五步：

1. 重建`<details>`来源文件列表。
2. 用已知文件路径匹配空括号引用。
3. 用通用正则匹配任意文件路径引用。
4. 用basename映射解析`[Sources: barename:line]()`。
5. 剥离冗余空括号。

```mermaid
flowchart TD
Input["LLM输出Markdown"] --> Details["重建来源文件折叠块"]
Details --> Known["匹配已知文件路径引用"]
Known --> Generic["匹配通用文件路径引用"]
Generic --> Prefixed["解析Sources前缀引用"]
Prefixed --> Strip["剥离冗余空括号"]
Strip --> Output["标准化Markdown"]
```

**图表来源**
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)

**章节来源**
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)

### 结构解析与容错

结构解析流程如下：

1. 去除Markdown围栏。
2. 提取`<wiki_structure>`块，若缺失则尝试从打开标签恢复。
3. 清理控制字符并转义非法`&`。
4. 尝试严格XML解析。
5. 若失败或无页面，回退到正则提取。
6. 可选解析sections与rootSections。

```mermaid
flowchart TD
Raw["原始XML文本"] --> Clean["清理围栏与控制字符"]
Clean --> Extract["提取wiki_structure块"]
Extract --> ParseStrict{"严格XML解析成功?"}
ParseStrict --> |是| BuildPages["构建pages"]
ParseStrict --> |否| RegexFallback["正则回退"]
RegexFallback --> BuildPages
BuildPages --> Sections{"是否需要sections?"}
Sections --> |是| ParseSections["解析sections"]
Sections --> |否| Done["返回结构模型"]
ParseSections --> Done
```

**图表来源**
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

**章节来源**
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

### 异步处理与SSE进度流

任务提交后，前端可通过SSE订阅进度。服务端每秒轮询任务状态，直到达到终态（完成或失败），然后发送`done`或`error`事件。

```mermaid
sequenceDiagram
participant Frontend as "前端"
participant Router as "路由层"
participant Registry as "任务注册表"
Frontend->>Router : GET /wiki/tasks/{task_id}/stream
Router->>Registry : get(task_id)
loop 每秒轮询
Router->>Registry : get(task_id)
alt 任务已完成
Router-->>Frontend : event : done
else 任务已失败
Router-->>Frontend : event : error
else 进行中
Router-->>Frontend : event : progress
end
end
```

**图表来源**
- [api/routers/wiki.py:287-319](file://api/routers/wiki.py#L287-L319)

**章节来源**
- [api/routers/wiki.py:287-319](file://api/routers/wiki.py#L287-L319)

### 错误处理与重试策略

- **页面级重试**：每页最多重试`WIKI_PAGE_RETRIES`次，失败后返回错误占位页面，保证整体任务继续。
- **任务级异常捕获**：`generate_repo_wiki`捕获所有异常，设置`FAILED`状态并记录错误信息。
- **日志记录**：关键节点均记录info/warning/exception日志，便于追踪。
- **SSE错误事件**：当任务不可用时，SSE返回`error`事件。

**章节来源**
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)
- [api/services/wiki/tasks.py:236-240](file://api/services/wiki/tasks.py#L236-L240)
- [api/routers/wiki.py:287-319](file://api/routers/wiki.py#L287-L319)

## 依赖关系分析

```mermaid
graph LR
Schemas["数据模型<br/>schemas/wiki.py, schemas/repo.py"] --> Router["路由层<br/>routers/wiki.py"]
Schemas --> Tasks["任务服务<br/>tasks.py"]
Prompts["提示词<br/>prompts.py"] --> Tasks
Structure["结构解析<br/>structure.py"] --> Tasks
Content["内容后处理<br/>content.py"] --> Tasks
IO["IO与缓存<br/>io.py"] --> Tasks
IO --> Router
Tasks --> Registry["任务注册表<br/>TaskRegistry"]
```

**图表来源**
- [api/schemas/wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)
- [api/schemas/repo.py:1-60](file://api/schemas/repo.py#L1-L60)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)

**章节来源**
- [api/services/wiki/__init__.py:1-31](file://api/services/wiki/__init__.py#L1-L31)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)

## 性能与并发特性

- **仓库级并发**：默认`DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS`为CPU核数的一半，避免过多任务争抢资源。
- **页面级并发**：`DEEPWIKI_WIKI_PAGE_CONCURRENCY`默认为1，保证页面生成顺序可控。
- **重试预算**：`DEEPWIKI_WIKI_PAGE_RETRIES`默认为2，防止瞬时错误导致任务失败。
- **TTL清理**：`DEEPWIKI_WIKI_TASK_TTL_SECONDS`默认为300秒，减少内存占用。
- **缓存命中**：避免重复生成，显著降低LLM调用与IO开销。
- **SSE轮询间隔**：固定1秒，平衡实时性与服务器压力。

优化建议：

- 对于大型仓库，可适当提高页面级并发，但需评估LLM速率限制。
- 对高频访问仓库启用缓存预热。
- 监控TTL清理频率，调整任务保留时长。

[本节为通用指导，无需特定文件来源]

## 故障排查指南

常见问题与定位方法：

- **任务一直pending**：检查是否有其他活跃任务占用信号量，确认`DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS`配置。
- **页面生成失败**：查看日志中的警告信息，确认重试次数是否耗尽；检查LLM提供商可用性。
- **缓存无法写入**：检查磁盘权限与`wikicache`目录是否存在。
- **SSE连接断开**：确认任务未被TTL清理，或前端是否正确处理`error`事件。
- **结构解析失败**：检查LLM输出是否为合法XML，必要时查看正则回退日志。

**章节来源**
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)
- [api/services/wiki/io.py:52-73](file://api/services/wiki/io.py#L52-L73)
- [api/routers/wiki.py:287-319](file://api/routers/wiki.py#L287-L319)

## 结论

Wiki服务通过清晰的分层设计与健壮的容错机制，实现了从仓库到结构化文档的自动化生成。其任务状态机、并发控制、缓存策略与SSE进度流共同构成了高可用、可观测的Wiki生成流水线。未来可在增量更新、指标监控与更细粒度的并发调优方面进一步扩展。

[本节为总结，无需特定文件来源]

## 附录：API接口规范与数据模型

### HTTP接口

| 方法 | 路径 | 说明 | 请求体/参数 | 响应 |
|---|---|---|---|---|
| POST | `/export/wiki` | 导出Wiki内容为Markdown或JSON | `WikiExportRequest` | 文件下载 |
| GET | `/local_repo/structure` | 获取本地仓库文件树与README | `path`查询参数 | 文件树与README |
| GET | `/api/wiki_cache` | 读取Wiki缓存 | `owner`, `repo`, `repo_type`, `language` | `WikiCacheData`或空 |
| DELETE | `/api/wiki_cache` | 删除Wiki缓存 | 同上 + `authorization_code` | 成功消息或错误 |
| GET | `/api/processed_projects` | 列出已处理项目 | 无 | `ProcessedProjectEntry[]` |
| POST | `/wiki/tasks` | 提交Wiki生成任务 | `WikiTaskRequest` | `WikiTaskSubmitResult` |
| GET | `/wiki/tasks` | 列出任务 | `status`查询参数 | `WikiTaskSummary[]` |
| GET | `/wiki/tasks/{task_id}` | 查询任务状态 | `task_id`路径参数 | `WikiTaskStatus` |
| GET | `/wiki/tasks/{task_id}/stream` | SSE进度流 | `task_id`路径参数 | `text/event-stream` |

**章节来源**
- [api/routers/wiki.py:53-319](file://api/routers/wiki.py#L53-L319)

### 数据模型

| 模型 | 字段 | 类型 | 说明 |
|---|---|---|---|
| `WikiPage` | `id` | `str` | 页面唯一标识 |
| `WikiPage` | `title` | `str` | 页面标题 |
| `WikiPage` | `content` | `str` | Markdown内容 |
| `WikiPage` | `filePaths` | `list[str]` | 相关文件路径 |
| `WikiPage` | `importance` | `str` | 重要性：high/medium/low |
| `WikiPage` | `relatedPages` | `list[str]` | 相关页面ID |
| `WikiSection` | `id` | `str` | 分区ID |
| `WikiSection` | `title` | `str` | 分区标题 |
| `WikiSection` | `pages` | `list[str]` | 页面ID列表 |
| `WikiSection` | `subsections` | `list[str]|None` | 子分区ID列表 |
| `WikiStructureModel` | `id` | `str` | 结构ID |
| `WikiStructureModel` | `title` | `str` | 总标题 |
| `WikiStructureModel` | `description` | `str` | 描述 |
| `WikiStructureModel` | `pages` | `list[WikiPage]` | 页面列表 |
| `WikiStructureModel` | `sections` | `list[WikiSection]|None` | 分区列表 |
| `WikiStructureModel` | `rootSections` | `list[str]|None` | 根分区ID |
| `WikiCacheData` | `wiki_structure` | `WikiStructureModel` | 结构模型 |
| `WikiCacheData` | `generated_pages` | `dict[str, WikiPage]` | 页面字典 |
| `WikiCacheData` | `repo` | `RepoInfo|None` | 仓库信息 |
| `WikiCacheData` | `provider` | `str|None` | 模型提供者 |
| `WikiCacheData` | `model` | `str|None` | 模型名称 |
| `WikiTaskSummary` | `id` | `str` | 任务ID |
| `WikiTaskSummary` | `owner` | `str` | 仓库所有者 |
| `WikiTaskSummary` | `repo` | `str` | 仓库名 |
| `WikiTaskSummary` | `repo_type` | `str` | 仓库类型 |
| `WikiTaskSummary` | `language` | `str` | 语言 |
| `WikiTaskSummary` | `status` | `TaskStatus` | 任务状态 |
| `WikiTaskSummary` | `pages_done` | `int` | 已完成页面数 |
| `WikiTaskSummary` | `pages_total` | `int` | 总页面数 |
| `WikiTaskSummary` | `current_page_ids` | `list[str]` | 当前处理页面ID |
| `WikiTaskSummary` | `error` | `str|None` | 错误信息 |
| `WikiTaskSummary` | `submitted_at` | `int` | 提交时间戳 |
| `WikiTaskStatus` | `wiki_structure` | `WikiStructureModel|None` | 结构模型 |

**章节来源**
- [api/schemas/wiki.py:8-125](file://api/schemas/wiki.py#L8-L125)
- [api/schemas/repo.py:11-60](file://api/schemas/repo.py#L11-L60)