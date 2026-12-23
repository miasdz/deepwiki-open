# Wiki路由模块

<cite>
**本文引用的文件**   
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
- [api/schemas/repo.py](file://api/schemas/repo.py)
- [api/services/wiki/__init__.py](file://api/services/wiki/__init__.py)
- [api/services/wiki/tasks.py](file://api/services/wiki/tasks.py)
- [api/services/wiki/content.py](file://api/services/wiki/content.py)
- [api/services/wiki/structure.py](file://api/services/wiki/structure.py)
- [api/services/wiki/io.py](file://api/services/wiki/io.py)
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
10. [附录：API使用示例](#附录api使用示例)

## 简介
本模块为 DeepWiki-Open 的 Wiki 路由与服务层，负责仓库文档生成的任务管理、内容生成、缓存与导出。它提供 REST API 用于提交 Wiki 生成任务、查询任务状态与进度、获取已处理项目列表、读取/删除缓存以及导出 Markdown/JSON 文档。后端通过异步任务注册表进行并发控制与状态管理，结合 RAG 流水线调用大模型完成结构与页面内容生成，并将结果持久化为 JSON 缓存，同时支持 SSE 流式推送进度。

## 项目结构
Wiki 相关代码主要分布在以下位置：
- 路由层：FastAPI 路由定义与请求/响应校验
- 数据模型：Pydantic Schema 定义 Wiki 结构、任务状态、缓存数据等
- 服务层：任务调度、并发控制、结构解析、内容生成与后处理、IO 缓存与导出

```mermaid
graph TB
A["FastAPI 路由<br/>api/routers/wiki.py"] --> B["任务注册表与执行器<br/>api/services/wiki/tasks.py"]
A --> C["IO 与缓存接口<br/>api/services/wiki/io.py"]
B --> D["结构解析<br/>api/services/wiki/structure.py"]
B --> E["内容后处理<br/>api/services/wiki/content.py"]
B --> F["RAG 聊天管线<br/>api/services/research.py(外部)"]
C --> G["文件系统缓存<br/>wikicache/*.json"]
A --> H["Schema 校验<br/>api/schemas/wiki.py, api/schemas/repo.py"]
```

**图表来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/services/wiki/io.py:1-236](file://api/services/wiki/io.py#L1-L236)
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/schemas/wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)
- [api/schemas/repo.py:1-60](file://api/schemas/repo.py#L1-L60)

**章节来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/__init__.py:1-31](file://api/services/wiki/__init__.py#L1-L31)

## 核心组件
- 路由层（FastAPI）
  - 提交任务、列出任务、查询任务状态、SSE 流式进度
  - 读取/删除缓存、列出已处理项目
  - 本地仓库结构读取、Markdown/JSON 导出
- 数据模型（Schema）
  - WikiPage、WikiSection、WikiStructureModel、WikiCacheData
  - WikiTaskRequest、WikiTaskSummary、WikiTaskStatus、TaskStatus
- 任务管理与执行
  - WikiTask：运行时状态、进度、错误信息
  - TaskRegistry：任务去重、并发信号量、TTL 清理
  - generate_repo_wiki：状态机驱动的结构确定与页面生成
- 结构与内容
  - structure.py：读取文件树、默认分支检测、XML 结构解析
  - content.py：引用链接后处理、主机特定 URL 生成
- IO 与缓存
  - io.py：缓存路径、读写、删除、扫描、导出函数

**章节来源**
- [api/schemas/wiki.py:1-125](file://api/schemas/wiki.py#L1-L125)
- [api/schemas/repo.py:1-60](file://api/schemas/repo.py#L1-L60)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/services/wiki/io.py:1-236](file://api/services/wiki/io.py#L1-L236)

## 架构总览
Wiki 路由将 HTTP 请求映射到服务层，任务在内存中运行并通过信号量限制并发；完成后写入 JSON 缓存并暴露给前端。SSE 流提供实时进度。

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Router as "FastAPI 路由<br/>/wiki/tasks"
participant Registry as "任务注册表<br/>TaskRegistry"
participant Worker as "生成器<br/>generate_repo_wiki"
participant Structure as "结构解析<br/>_determine_structure"
participant Pages as "页面生成<br/>_generate_pages"
participant IO as "缓存IO<br/>save_wiki_cache"
Client->>Router : POST /wiki/tasks {owner, repo, type, ...}
Router->>Registry : submit(WikiTask.from_wiki_request(...))
alt 已有活跃任务
Registry-->>Router : joined=true
else 命中缓存
Registry-->>Router : from_cache=true
else 新建任务
Registry->>Worker : asyncio.create_task(_run)
Worker->>Structure : 读取文件树 + README + LLM 结构
Structure-->>Worker : WikiStructureModel
Worker->>Pages : 并发生成页面
Pages-->>Worker : dict[page_id -> WikiPage]
Worker->>IO : save_wiki_cache(...)
IO-->>Worker : success
Worker-->>Registry : COMPLETED
Registry-->>Router : created=true
end
Router-->>Client : {task_id, status, created/joined/from_cache}
```

**图表来源**
- [api/routers/wiki.py:234-244](file://api/routers/wiki.py#L234-L244)
- [api/services/wiki/tasks.py:161-199](file://api/services/wiki/tasks.py#L161-L199)
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)
- [api/services/wiki/io.py:52-72](file://api/services/wiki/io.py#L52-L72)

## 详细组件分析

### 路由层（FastAPI）
- 导出接口
  - POST /export/wiki：根据传入的 pages 和 format 返回 Markdown 或 JSON 下载
- 本地仓库结构
  - GET /local_repo/structure：遍历目录、过滤隐藏/虚拟环境、读取 README.md
- 缓存接口
  - GET /api/wiki_cache：按 owner/repo/type/language 读取缓存
  - DELETE /api/wiki_cache：可选授权码校验后删除缓存
  - GET /api/processed_projects：列出所有已处理项目
- 任务接口
  - POST /wiki/tasks：提交任务（get-or-create），返回 created/joined/from_cache
  - GET /wiki/tasks：列出 active/completed/全部任务
  - GET /wiki/tasks/{task_id}：单任务状态
  - GET /wiki/tasks/{task_id}/stream：SSE 事件流（progress/done/error）

```mermaid
flowchart TD
Start(["POST /export/wiki"]) --> Parse["解析请求参数<br/>repo_url, pages, format"]
Parse --> Export{"format == markdown?"}
Export --> |是| GenMD["生成 Markdown 文本"]
Export --> |否| GenJSON["生成 JSON 文本"]
GenMD --> Resp["返回 Response<br/>Content-Disposition"]
GenJSON --> Resp
```

**图表来源**
- [api/routers/wiki.py:53-94](file://api/routers/wiki.py#L53-L94)
- [api/services/wiki/io.py:146-235](file://api/services/wiki/io.py#L146-L235)

**章节来源**
- [api/routers/wiki.py:53-94](file://api/routers/wiki.py#L53-L94)
- [api/routers/wiki.py:97-152](file://api/routers/wiki.py#L97-L152)
- [api/routers/wiki.py:155-231](file://api/routers/wiki.py#L155-L231)
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)

### 任务管理与并发控制
- WikiTask
  - 保存请求、状态、进度、当前页 ID 列表、结构、错误、提交时间
  - to_status/to_summary 对外暴露，不泄露 token
- TaskRegistry
  - 维护 _tasks 字典、asyncio.Lock、Semaphore(max_concurrent)
  - submit：去重（同 repo_key 且非终态则 joined）、缓存命中（from_cache）、创建异步任务
  - _run：受信号量限流，结束后安排 TTL 清理
- 环境变量
  - DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS：全局并发上限（默认 CPU 核数的一半，最小 1）
  - DEEPWIKI_WIKI_PAGE_CONCURRENCY：单任务内页面并发（默认 1）
  - DEEPWIKI_WIKI_PAGE_RETRIES：每页重试次数（默认 2）
  - DEEPWIKI_WIKI_TASK_TTL_SECONDS：终态任务保留时长（默认 300s）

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
+pages_total()
+to_status()
+to_summary()
}
class TaskRegistry {
-_tasks
-_lock
-_semaphore
+get(id)
+active()
+remove(id)
+submit(task, async_func)
-_run(task, func)
-_schedule_remove(task)
}
WikiTask --> "1" TaskRegistry : "由注册表调度"
```

**图表来源**
- [api/services/wiki/tasks.py:73-138](file://api/services/wiki/tasks.py#L73-L138)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)

**章节来源**
- [api/services/wiki/tasks.py:52-71](file://api/services/wiki/tasks.py#L52-L71)
- [api/services/wiki/tasks.py:73-138](file://api/services/wiki/tasks.py#L73-L138)
- [api/services/wiki/tasks.py:140-209](file://api/services/wiki/tasks.py#L140-L209)

### Wiki 结构定义与解析
- WikiPage：id、title、content、filePaths、importance、relatedPages
- WikiSection：id、title、pages、subsections
- WikiStructureModel：id、title、description、pages、sections、rootSections
- parse_wiki_structure：清洗 LLM 输出（去除 fence、控制字符、转义裸 &），优先 XML 解析，失败回退正则提取 page/section，最终构建 WikiStructureModel

```mermaid
flowchart TD
In(["LLM 输出文本"]) --> Clean["去除 fence 与控制字符<br/>转义裸 &"]
Clean --> TryXML{"XML 可解析?"}
TryXML --> |是| BuildHeader["提取 title/description"]
BuildHeader --> ExtractPages["遍历 <page> 元素"]
ExtractPages --> Sections{"comprehensive?"}
Sections --> |是| ExtractSections["解析 <section>/<page_ref>/<section_ref>"]
Sections --> |否| SkipSections["跳过 sections"]
TryXML --> |否| RegexFallback["正则回退：<page>/<section>"]
RegexFallback --> BuildHeader
ExtractPages --> Result["WikiStructureModel"]
ExtractSections --> Result
SkipSections --> Result
```

**图表来源**
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

**章节来源**
- [api/services/wiki/structure.py:21-52](file://api/services/wiki/structure.py#L21-L52)
- [api/services/wiki/structure.py:55-67](file://api/services/wiki/structure.py#L55-L67)
- [api/services/wiki/structure.py:69-110](file://api/services/wiki/structure.py#L69-L110)
- [api/services/wiki/structure.py:113-176](file://api/services/wiki/structure.py#L113-L176)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

### 页面生成流程与内容后处理
- _determine_structure：克隆/下载仓库、检测默认分支、读取文件树与 README、构造 prompt、调用 research_chat 得到结构
- _generate_pages：并发生成页面（受 WIKI_PAGE_CONCURRENCY 限制），每页带重试（WIKI_PAGE_RETRIES），失败时返回占位错误内容
- _generate_page：构造 prompt、流式调用 research_chat、去除 markdown fence、post_process_wiki_content 修正引用与“相关文件”块
- post_process_wiki_content：
  - 重建 <details><summary>Relevant source files</summary> 块
  - 解析已知 filePaths 的空括号引用
  - 通用文件路径引用解析
  - [Sources: name:line]() 前缀解析
  - 清理冗余空括号

```mermaid
sequenceDiagram
participant T as "WikiTask"
participant S as "_determine_structure"
participant P as "_generate_pages"
participant PG as "_generate_page"
participant C as "post_process_wiki_content"
T->>S : 读取文件树 + README + LLM 结构
S-->>T : WikiStructureModel
T->>P : 并发生成 pages
loop 每个 page
P->>PG : 构造 prompt + research_chat
PG-->>P : 原始内容
P->>C : 后处理链接/细节块
C-->>P : 规范化内容
end
P-->>T : dict[page_id -> WikiPage]
```

**图表来源**
- [api/services/wiki/tasks.py:315-358](file://api/services/wiki/tasks.py#L315-L358)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)
- [api/services/wiki/tasks.py:371-406](file://api/services/wiki/tasks.py#L371-L406)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)

**章节来源**
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)
- [api/services/wiki/tasks.py:268-312](file://api/services/wiki/tasks.py#L268-L312)
- [api/services/wiki/tasks.py:315-358](file://api/services/wiki/tasks.py#L315-L358)
- [api/services/wiki/tasks.py:371-406](file://api/services/wiki/tasks.py#L371-L406)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)

### 缓存策略与导出
- 缓存路径：{deepwiki_root}/wikicache/deepwiki_cache_{repo_type}_{owner}_{repo}_{language}.json
- 操作：
  - wiki_cache_exists：判断是否存在
  - read_wiki_cache：异步读取并反序列化为 WikiCacheData
  - save_wiki_cache：序列化写入，异常记录日志
  - delete_wiki_cache：删除指定缓存
  - list_wiki_cache：扫描目录，解析文件名元数据，返回 WikiTaskSummary 列表
  - export_wiki：生成 Markdown 或 JSON 导出文本
- 路由集成：
  - GET /api/wiki_cache：读取缓存，未命中返回 200 null
  - DELETE /api/wiki_cache：可选授权码校验后删除
  - GET /api/processed_projects：列出已处理项目

```mermaid
flowchart TD
Save["save_wiki_cache(...)"] --> Path["计算缓存路径"]
Path --> Write["asave(wiki_cache, path)"]
Write --> Done{"成功?"}
Done --> |是| OK["返回 True"]
Done --> |否| Log["记录异常并返回 False"]
Read["read_wiki_cache(...)"] --> Exists{"存在?"}
Exists --> |否| Null["返回 None"]
Exists --> |是| Load["aload(WikiCacheData, path)"]
Load --> Return["返回 WikiCacheData 或 None"]
```

**图表来源**
- [api/services/wiki/io.py:26-72](file://api/services/wiki/io.py#L26-L72)
- [api/services/wiki/io.py:92-143](file://api/services/wiki/io.py#L92-L143)
- [api/services/wiki/io.py:146-235](file://api/services/wiki/io.py#L146-L235)

**章节来源**
- [api/services/wiki/io.py:21-23](file://api/services/wiki/io.py#L21-L23)
- [api/services/wiki/io.py:26-72](file://api/services/wiki/io.py#L26-L72)
- [api/services/wiki/io.py:75-89](file://api/services/wiki/io.py#L75-L89)
- [api/services/wiki/io.py:92-143](file://api/services/wiki/io.py#L92-L143)
- [api/services/wiki/io.py:146-235](file://api/services/wiki/io.py#L146-L235)

## 依赖关系分析
- 路由依赖 schemas 做输入校验，依赖 services.wiki 暴露的任务与 IO 能力
- 任务执行依赖 repository（Repo）、rag（索引检查与准备）、research（聊天管线）
- 结构解析依赖 config.iterate_files 与系统 git 命令
- 内容后处理纯函数，无外部副作用

```mermaid
graph LR
Router["routers/wiki.py"] --> Schemas["schemas/wiki.py, schemas/repo.py"]
Router --> Services["services/wiki/__init__.py"]
Services --> Tasks["services/wiki/tasks.py"]
Services --> IO["services/wiki/io.py"]
Tasks --> Repo["repository.Repo"]
Tasks --> RAG["rag.repo_index_exist"]
Tasks --> Research["services.research"]
Tasks --> Structure["services/wiki/structure.py"]
Tasks --> Content["services/wiki/content.py"]
```

**图表来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/__init__.py:1-31](file://api/services/wiki/__init__.py#L1-L31)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/services/wiki/io.py:1-236](file://api/services/wiki/io.py#L1-L236)

**章节来源**
- [api/routers/wiki.py:1-319](file://api/routers/wiki.py#L1-L319)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)

## 性能与并发
- 全局并发：DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS（默认 CPU 半核，最小 1）
- 页面并发：DEEPWIKI_WIKI_PAGE_CONCURRENCY（默认 1，可提升吞吐但需评估 LLM 限流）
- 重试预算：DEEPWIKI_WIKI_PAGE_RETRIES（默认 2），失败页面以占位错误继续
- 任务 TTL：DEEPWIKI_WIKI_TASK_TTL_SECONDS（默认 300s），终态任务自动清理
- 建议
  - 高吞吐场景适当提高页面并发，但注意模型速率限制
  - 对大型仓库，合理设置 excluded_dirs/excluded_files 减少 I/O 与 LLM 上下文
  - 监控磁盘空间与缓存目录大小，定期清理过期缓存

[本节为通用指导，无需具体文件引用]

## 故障排查
- 任务 404：GET /wiki/tasks/{task_id} 或 stream 中若任务不存在，返回 404；前端应回退到缓存读取
- 缓存删除失败：DELETE /api/wiki_cache 可能因权限或路径问题抛出 500；检查日志与授权码
- 本地仓库结构读取失败：GET /local_repo/structure 返回 404/500；确认路径有效与可读
- 导出格式不支持：POST /export/wiki 仅支持 markdown/json，其他格式抛出不支持异常
- 页面生成失败：查看任务 error 字段；失败页面会包含错误占位内容，不影响整体完成

**章节来源**
- [api/routers/wiki.py:277-319](file://api/routers/wiki.py#L277-L319)
- [api/routers/wiki.py:180-216](file://api/routers/wiki.py#L180-L216)
- [api/routers/wiki.py:97-152](file://api/routers/wiki.py#L97-L152)
- [api/services/wiki/io.py:52-72](file://api/services/wiki/io.py#L52-L72)

## 结论
Wiki 路由模块以 FastAPI 为入口，结合内存任务注册表与信号量实现可控并发，配合 RAG 流水线完成仓库结构与页面内容生成，并通过 JSON 缓存与 SSE 流提供高效的前端交互体验。其设计兼顾健壮性（重试、回退解析、TTL 清理）与可扩展性（多仓库类型、多语言、导出格式）。

[本节为总结，无需具体文件引用]

## 附录：API使用示例
以下为常见用法说明（不含具体代码片段，请参考对应源码路径）：

- 提交 Wiki 生成任务
  - 方法：POST /wiki/tasks
  - 请求体：参考 WikiTaskRequest 字段（owner、repo、type、token、provider、model、language、excluded/included 列表、comprehensive 等）
  - 响应：WikiTaskSubmitResult（task_id、status、created/joined/from_cache）
  - 参考：[api/routers/wiki.py:234-244](file://api/routers/wiki.py#L234-L244)、[api/schemas/repo.py:11-21](file://api/schemas/repo.py#L11-L21)

- 查询任务状态与进度
  - 方法：GET /wiki/tasks/{task_id}
  - 响应：WikiTaskStatus（含 pages_done、pages_total、current_page_ids、error、wiki_structure）
  - 参考：[api/routers/wiki.py:277-284](file://api/routers/wiki.py#L277-L284)、[api/schemas/wiki.py:123-125](file://api/schemas/wiki.py#L123-L125)

- 订阅 SSE 进度流
  - 方法：GET /wiki/tasks/{task_id}/stream
  - 事件：progress、done、error
  - 参考：[api/routers/wiki.py:287-319](file://api/routers/wiki.py#L287-L319)

- 列出任务
  - 方法：GET /wiki/tasks?status=active|completed
  - 响应：list[WikiTaskSummary]
  - 参考：[api/routers/wiki.py:247-275](file://api/routers/wiki.py#L247-L275)、[api/schemas/wiki.py:93-121](file://api/schemas/wiki.py#L93-L121)

- 读取/删除缓存
  - 读取：GET /api/wiki_cache?owner=&repo=&repo_type=&language=
  - 删除：DELETE /api/wiki_cache?owner=&repo=&repo_type=&language=&authorization_code=
  - 参考：[api/routers/wiki.py:155-216](file://api/routers/wiki.py#L155-L216)、[api/services/wiki/io.py:38-89](file://api/services/wiki/io.py#L38-L89)

- 列出已处理项目
  - 方法：GET /api/processed_projects
  - 响应：list[ProcessedProjectEntry]
  - 参考：[api/routers/wiki.py:219-231](file://api/routers/wiki.py#L219-L231)、[api/services/wiki/io.py:128-143](file://api/services/wiki/io.py#L128-L143)

- 导出 Wiki
  - 方法：POST /export/wiki
  - 请求体：WikiExportRequest（repo_url、pages、format）
  - 响应：Markdown 或 JSON 文件下载
  - 参考：[api/routers/wiki.py:53-94](file://api/routers/wiki.py#L53-L94)、[api/services/wiki/io.py:146-235](file://api/services/wiki/io.py#L146-L235)

- 本地仓库结构
  - 方法：GET /local_repo/structure?path=
  - 响应：file_tree、readme
  - 参考：[api/routers/wiki.py:97-152](file://api/routers/wiki.py#L97-L152)