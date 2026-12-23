# Wiki文档生成

<cite>
**本文档引用的文件**
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
- [api/services/wiki/tasks.py](file://api/services/wiki/tasks.py)
- [api/services/wiki/io.py](file://api/services/wiki/io.py)
- [api/services/wiki/content.py](file://api/services/wiki/content.py)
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
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)

## 简介
本章节面向Wiki文档生成功能，重点说明任务状态机、并发控制、缓存策略、增量更新与重试机制，以及任务注册表TaskRegistry的使用方式。该功能通过FastAPI路由暴露接口，后端服务负责仓库索引构建、结构确定、页面生成与缓存落盘，前端通过SSE流式获取任务进度。

## 项目结构
Wiki相关代码主要分布在以下模块：
- API层：路由定义、请求/响应模型
- 服务层：任务调度、状态机、并发控制、缓存IO、内容后处理
- 测试：任务状态机行为验证

```mermaid
graph TB
subgraph "API层"
R["wiki路由<br/>api/routers/wiki.py"]
S["数据模型<br/>api/schemas/wiki.py"]
end
subgraph "服务层"
T["任务与状态机<br/>api/services/wiki/tasks.py"]
IO["缓存IO<br/>api/services/wiki/io.py"]
C["内容后处理<br/>api/services/wiki/content.py"]
end
R --> T
R --> IO
T --> IO
T --> C
S --- R
S --- T
```

**图表来源**
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/io.py:26-125](file://api/services/wiki/io.py#L26-L125)
- [api/services/wiki/content.py:100-167](file://api/services/wiki/content.py#L100-L167)
- [api/schemas/wiki.py:45-125](file://api/schemas/wiki.py#L45-L125)

**章节来源**
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/io.py:26-125](file://api/services/wiki/io.py#L26-L125)
- [api/services/wiki/content.py:100-167](file://api/services/wiki/content.py#L100-L167)
- [api/schemas/wiki.py:45-125](file://api/schemas/wiki.py#L45-L125)

## 核心组件
- 任务注册表 TaskRegistry：管理任务生命周期、并发限制、去重与TTL清理
- 任务 WikiTask：内存中的任务状态，包含请求、状态、进度、结构、错误等
- 状态机 generate_repo_wiki：驱动任务从PENDING到COMPLETED/FAILED的完整流程
- 缓存IO wiki_cache_exists/save_wiki_cache：检查与持久化Wiki缓存
- 内容后处理 post_process_wiki_content：将LLM输出规范化为带链接的Markdown

**章节来源**
- [api/services/wiki/tasks.py:73-137](file://api/services/wiki/tasks.py#L73-L137)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/tasks.py:212-265](file://api/services/wiki/tasks.py#L212-L265)
- [api/services/wiki/io.py:32-72](file://api/services/wiki/io.py#L32-L72)
- [api/services/wiki/content.py:100-167](file://api/services/wiki/content.py#L100-L167)

## 架构总览
整体调用链如下：
- 前端提交Wiki任务POST /wiki/tasks
- 路由调用registry.submit，返回created/joined/from_cache
- 后台异步执行generate_repo_wiki，依次进入INDEXING→DETERMINING_STRUCTURE→GENERATING→COMPLETED/FAILED
- 页面级生成使用WIKI_PAGE_CONCURRENCY并发，单页失败按WIKI_PAGE_RETRIES重试
- 完成后调用save_wiki_cache写入磁盘；下次提交时优先走from_cache
- 前端通过GET /wiki/tasks/{task_id}/stream拉取SSE事件（progress/done/error）

```mermaid
sequenceDiagram
participant FE as "前端"
participant API as "FastAPI路由<br/>api/routers/wiki.py"
participant REG as "TaskRegistry<br/>tasks.py"
participant SM as "状态机<br/>generate_repo_wiki"
participant IO as "缓存IO<br/>io.py"
participant CT as "内容后处理<br/>content.py"
FE->>API : POST /wiki/tasks
API->>REG : submit(WikiTask, async_func=generate_repo_wiki)
alt 已有活跃任务
REG-->>API : joined + status
else 命中缓存
REG->>IO : wiki_cache_exists(...)
IO-->>REG : true
REG-->>API : from_cache + COMPLETED
else 新建任务
REG->>SM : _run(generate_repo_wiki)
SM->>IO : save_wiki_cache(...)
IO-->>SM : ok
SM-->>REG : 完成
REG-->>API : created + PENDING
end
FE->>API : GET /wiki/tasks/{id}/stream
API->>REG : get(id)
loop SSE轮询
REG-->>API : to_status()
API-->>FE : progress/done/error
end
```

**图表来源**
- [api/routers/wiki.py:234-318](file://api/routers/wiki.py#L234-L318)
- [api/services/wiki/tasks.py:161-209](file://api/services/wiki/tasks.py#L161-L209)
- [api/services/wiki/tasks.py:212-265](file://api/services/wiki/tasks.py#L212-L265)
- [api/services/wiki/io.py:32-72](file://api/services/wiki/io.py#L32-L72)

## 详细组件分析

### 任务状态机与转换逻辑
状态包括：
- PENDING：任务已创建但未开始
- INDEXING：正在构建仓库索引（若不存在）
- DETERMINING_STRUCTURE：正在确定Wiki结构
- GENERATING：正在生成页面
- COMPLETED：全部页面生成并保存成功
- FAILED：发生异常或不可恢复错误

关键流程：
- 若索引不存在则进入INDEXING并构建索引
- 随后进入DETERMINING_STRUCTURE，解析文件树与README，调用LLM得到结构
- 进入GENERATING，并行生成所有页面，逐页重试，最终保存缓存并标记COMPLETED
- 任何未捕获异常都会置为FAILED并记录错误信息

```mermaid
stateDiagram-v2
[*] --> PENDING
PENDING --> INDEXING : "索引不存在"
PENDING --> DETERMINING_STRUCTURE : "索引存在"
INDEXING --> DETERMINING_STRUCTURE : "索引构建完成"
DETERMINING_STRUCTURE --> GENERATING : "结构确定完成"
GENERATING --> COMPLETED : "所有页面保存成功"
GENERATING --> FAILED : "异常或不可恢复错误"
DETERMINING_STRUCTURE --> FAILED : "结构确定失败"
INDEXING --> FAILED : "索引构建失败"
COMPLETED --> [*]
FAILED --> [*]
```

**图表来源**
- [api/services/wiki/tasks.py:212-265](file://api/services/wiki/tasks.py#L212-L265)

**章节来源**
- [api/services/wiki/tasks.py:212-265](file://api/services/wiki/tasks.py#L212-L265)
- [tests/backend/services/test_wiki_task.py:129-163](file://tests/backend/services/test_wiki_task.py#L129-L163)

### 并发控制机制
- MAX_CONCURRENT_WIKI_TASKS：全局并发池大小，默认值为CPU核数的一半（最小1），通过环境变量DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS覆盖
- WIKI_PAGE_CONCURRENCY：单个任务内页面生成的并发度，默认1（顺序），通过DEEPWIKI_WIKI_PAGE_CONCURRENCY覆盖
- 实现要点：
  - TaskRegistry在构造时使用asyncio.Semaphore(max_concurrent)限制同时运行的任务数量
  - _run方法在进入业务函数前acquire信号量，完成后触发TTL清理
  - _generate_pages内部再创建一个Semaphore(max(1, WIKI_PAGE_CONCURRENCY))限制页面并发

```mermaid
flowchart TD
Start(["submit"]) --> CheckActive{"是否存在活跃任务?"}
CheckActive --> |是| ReturnJoined["返回joined + 当前status"]
CheckActive --> |否| CheckCache{"缓存存在?"}
CheckCache --> |是| ReturnFromCache["返回from_cache + COMPLETED"]
CheckCache --> |否| CreateTask["创建异步任务并加入注册表"]
CreateTask --> AcquireSem["acquire 全局信号量"]
AcquireSem --> RunFunc["执行 generate_repo_wiki"]
RunFunc --> ReleaseSem["释放信号量"]
ReleaseSem --> ScheduleRemove["安排TTL清理"]
ScheduleRemove --> End(["结束"])
```

**图表来源**
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

**章节来源**
- [api/services/wiki/tasks.py:59-70](file://api/services/wiki/tasks.py#L59-L70)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

### 缓存策略与增量更新
- 缓存路径规则：wikicache/deepwiki_cache_{repo_type}_{owner}_{repo}_{language}.json
- 检查缓存：wiki_cache_exists(owner, repo, repo_type, language)
- 保存缓存：save_wiki_cache(owner, repo, repo_type, language, WikiCacheData)
- 增量更新语义：
  - 提交任务时若缓存存在，直接返回from_cache，避免重复生成
  - 若索引不存在则重建索引，随后重新生成整个Wiki（无部分增量）
- 读取缓存：read_wiki_cache(owner, repo, repo_type, language)
- 删除缓存：delete_wiki_cache(owner, repo, repo_type, language)
- 列出缓存：list_wiki_cache() → 转换为WikiTaskSummary列表

```mermaid
flowchart TD
Submit["提交任务"] --> Exists{"缓存存在?"}
Exists --> |是| FromCache["返回from_cache + COMPLETED"]
Exists --> |否| BuildIndex["构建索引(如需要)"]
BuildIndex --> Determine["确定结构"]
Determine --> Generate["生成页面(含重试)"]
Generate --> Save["save_wiki_cache"]
Save --> Completed["标记COMPLETED"]
```

**图表来源**
- [api/services/wiki/io.py:26-125](file://api/services/wiki/io.py#L26-L125)
- [api/services/wiki/tasks.py:161-209](file://api/services/wiki/tasks.py#L161-L209)
- [api/services/wiki/tasks.py:242-265](file://api/services/wiki/tasks.py#L242-L265)

**章节来源**
- [api/services/wiki/io.py:26-125](file://api/services/wiki/io.py#L26-L125)
- [api/services/wiki/tasks.py:161-209](file://api/services/wiki/tasks.py#L161-L209)
- [api/services/wiki/tasks.py:242-265](file://api/services/wiki/tasks.py#L242-L265)

### 重试策略与容错
- 每页重试次数：WIKI_PAGE_RETRIES（默认2），通过DEEPWIKI_WIKI_PAGE_RETRIES覆盖
- 单页失败不会导致整个任务失败，而是返回一个包含错误占位内容的页面
- 页面生成流程：
  - _generate_page_with_retry循环尝试最多WIKI_PAGE_RETRIES+1次
  - 每次失败记录警告日志
  - 耗尽重试预算后，返回page.model_copy(update={"content": f"Error generating content: {last_error}"})
- 任务级失败：
  - 若结构确定或索引构建阶段抛出异常，任务置为FAILED并记录error

```mermaid
flowchart TD
StartPage["_generate_page_with_retry(page)"] --> Try["尝试_generate_page"]
Try --> Ok{"成功?"}
Ok --> |是| ReturnPage["返回生成的页面"]
Ok --> |否| RetryCount{"达到重试上限?"}
RetryCount --> |否| Try
RetryCount --> |是| Fallback["返回错误占位页面"]
```

**图表来源**
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)

**章节来源**
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)
- [tests/backend/services/test_wiki_task.py:129-163](file://tests/backend/services/test_wiki_task.py#L129-L163)

### 任务注册表TaskRegistry使用示例
- 提交任务：registry.submit(task, async_func=generate_repo_wiki)
  - 若存在活跃任务：返回joined
  - 若缓存存在：返回from_cache + COMPLETED
  - 否则：创建异步任务，返回created + PENDING
- 查询任务：registry.get(task_id)
- 移除任务：await registry.remove(task_id)
- 活动任务列表：registry.active()
- TTL清理：_schedule_remove在任务结束后延迟WIKI_TASK_TTL_SECONDS秒后移除

```mermaid
classDiagram
class TaskRegistry {
-dict _tasks
-Lock _lock
-Semaphore _semaphore
+get(id) WikiTask?
+active() WikiTask[]
+remove(id) WikiTask?
+submit(task, async_func) WikiTaskSubmitResult
-_run(task, func) void
-_schedule_remove(task) void
}
class WikiTask {
+request
+status
+pages_done
+current_page_ids
+wiki_structure
+default_branch
+error
+submitted_at
+to_status() WikiTaskStatus
+to_summary() WikiTaskSummary
}
TaskRegistry --> WikiTask : "管理"
```

**图表来源**
- [api/services/wiki/tasks.py:73-137](file://api/services/wiki/tasks.py#L73-L137)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)

**章节来源**
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)

### 内容后处理与链接生成
- RepoUrlContext封装仓库类型、URL与默认分支
- generate_file_url根据仓库类型生成web URL（GitHub/GitLab/BitBucket）
- post_process_wiki_content：
  - 重建“Relevant source files”details块
  - 解析多种引用形式并替换为真实链接
  - 去除冗余空括号

```mermaid
flowchart TD
Input["LLM输出Markdown"] --> Details["重建details块"]
Details --> Known["解析已知filePath引用"]
Known --> Generic["解析通用路径引用"]
Generic --> Prefixed["解析Sources:前缀引用"]
Prefixed --> Cleanup["去除冗余空括号"]
Cleanup --> Output["规范化Markdown"]
```

**图表来源**
- [api/services/wiki/content.py:100-167](file://api/services/wiki/content.py#L100-L167)

**章节来源**
- [api/services/wiki/content.py:100-167](file://api/services/wiki/content.py#L100-L167)

## 依赖关系分析
- API路由依赖：
  - schemas：WikiTaskRequest、WikiTaskStatus、WikiTaskSummary、WikiExportRequest等
  - services.wiki：registry、generate_repo_wiki、read_wiki_cache、delete_wiki_cache、export_wiki、list_processed_projects
- 服务层依赖：
  - repository.Repo：访问仓库
  - rag.repo_index_exist：判断索引是否存在
  - services.research.prepare_repo_index/research_chat：构建索引与聊天流
  - services.wiki.structure：检测默认分支、读取文件树、解析结构
  - services.wiki.prompts：构建结构与页面提示词
  - services.wiki.content：内容后处理与链接生成
  - services.wiki.io：缓存读写与导出

```mermaid
graph LR
Router["routers/wiki.py"] --> Schema["schemas/wiki.py"]
Router --> ServiceTasks["services/wiki/tasks.py"]
Router --> ServiceIO["services/wiki/io.py"]
ServiceTasks --> Repository["repository.Repo"]
ServiceTasks --> RAG["rag.repo_index_exist"]
ServiceTasks --> Research["services/research"]
ServiceTasks --> Structure["services/wiki/structure"]
ServiceTasks --> Prompts["services/wiki/prompts"]
ServiceTasks --> Content["services/wiki/content"]
ServiceTasks --> IO["services/wiki/io.py"]
```

**图表来源**
- [api/routers/wiki.py:23-32](file://api/routers/wiki.py#L23-L32)
- [api/services/wiki/tasks.py:9-45](file://api/services/wiki/tasks.py#L9-L45)

**章节来源**
- [api/routers/wiki.py:23-32](file://api/routers/wiki.py#L23-L32)
- [api/services/wiki/tasks.py:9-45](file://api/services/wiki/tasks.py#L9-L45)

## 性能与并发
- 全局并发：MAX_CONCURRENT_WIKI_TASKS（默认CPU核数/2，最小1）
- 页面并发：WIKI_PAGE_CONCURRENCY（默认1，可配置）
- 重试次数：WIKI_PAGE_RETRIES（默认2）
- 任务TTL：WIKI_TASK_TTL_SECONDS（默认300秒）
- 建议：
  - 在高并发场景下适当提高MAX_CONCURRENT_WIKI_TASKS，但需评估LLM限流与磁盘IO
  - 对大仓库可适当提升WIKI_PAGE_CONCURRENCY以缩短生成时间
  - 合理设置WIKI_PAGE_RETRIES以平衡稳定性与耗时

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
- 常见问题与定位：
  - 任务长时间停留在PENDING：检查是否有其他任务占用全局信号量，确认MAX_CONCURRENT_WIKI_TASKS是否过小
  - 任务卡在INDEXING：确认prepare_repo_index是否成功，查看日志中索引构建错误
  - 结构确定失败：检查文件树与README是否可读，LLM返回是否可解析
  - 页面生成失败：查看WIKI_PAGE_RETRIES是否足够，关注错误占位内容
  - 缓存无法保存：检查磁盘权限与路径，确认save_wiki_cache返回False的原因
- 诊断步骤：
  - 使用GET /wiki/tasks/{task_id}获取任务状态与错误信息
  - 使用GET /wiki/tasks/{task_id}/stream观察SSE事件（progress/done/error）
  - 检查wikicache目录下对应JSON文件是否存在且可读
  - 必要时调用DELETE /api/wiki_cache清理缓存后重试

**章节来源**
- [api/routers/wiki.py:277-318](file://api/routers/wiki.py#L277-L318)
- [api/services/wiki/io.py:52-89](file://api/services/wiki/io.py#L52-L89)
- [api/services/wiki/tasks.py:268-285](file://api/services/wiki/tasks.py#L268-L285)

## 结论
Wiki文档生成功能通过清晰的状态机与严格的并发控制，实现了高可用的批量页面生成与缓存复用。结合重试策略与内容后处理，系统在稳定性与用户体验之间取得良好平衡。生产部署时建议根据资源与外部服务限流情况调整并发与重试参数，并配合缓存清理策略保障磁盘空间。

[本节为总结性内容，不直接分析具体文件]