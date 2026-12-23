# Wiki结构服务

<cite>
**本文引用的文件**
- [api/services/wiki/structure.py](file://api/services/wiki/structure.py)
- [api/schemas/wiki.py](file://api/schemas/wiki.py)
- [api/services/wiki/tasks.py](file://api/services/wiki/tasks.py)
- [api/routers/wiki.py](file://api/routers/wiki.py)
- [api/services/wiki/prompts.py](file://api/services/wiki/prompts.py)
- [tests/backend/services/test_wiki_structure.py](file://tests/backend/services/test_wiki_structure.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与并发](#性能与并发)
8. [配置与自定义规则](#配置与自定义规则)
9. [调试与排错指南](#调试与排错指南)
10. [结论](#结论)

## 简介
Wiki结构服务负责从代码仓库中推断并生成结构化的Wiki文档。其核心流程包括：
- 读取本地克隆的仓库文件树与README，识别默认分支
- 调用大模型构建“Wiki结构”提示词，获取XML形式的页面与章节规划
- 解析XML响应，构建WikiStructureModel数据模型，包含页面、章节、根章节等
- 按页面并行生成内容，支持重试与错误占位
- 提供任务注册表、缓存读写、导出与SSE进度流等API

该服务将“代码库分析、模块层次提取、依赖关系识别、页面组织策略”统一为可配置的XML结构定义，并通过严格的解析与容错机制保证鲁棒性。

## 项目结构
Wiki结构相关代码主要位于后端服务的wiki子模块中，围绕以下职责划分：
- 结构解析：读取文件树、检测分支、解析LLM返回的XML结构
- 数据模型：Pydantic模型定义WikiPage、WikiSection、WikiStructureModel等
- 任务编排：任务提交、状态机推进、并发控制、重试与保存
- API路由：任务提交、查询、SSE流式进度、缓存读写、导出
- 提示词模板：综合型与简洁型结构提示词

```mermaid
graph TB
A["前端/调用方"] --> B["FastAPI路由<br/>api/routers/wiki.py"]
B --> C["任务注册表与状态机<br/>api/services/wiki/tasks.py"]
C --> D["结构确定流程<br/>_determine_structure()"]
D --> E["读取文件树与README<br/>read_repo_file_tree()"]
D --> F["检测默认分支<br/>detect_default_branch()"]
D --> G["构建提示词<br/>prompts.py"]
D --> H["调用RAG聊天管线<br/>research_chat()"]
H --> I["解析XML结构<br/>parse_wiki_structure()"]
I --> J["WikiStructureModel<br/>schemas/wiki.py"]
C --> K["页面生成与重试<br/>_generate_pages() / _generate_page()"]
C --> L["写入缓存<br/>save_wiki_cache()"]
B --> M["导出Markdown/JSON<br/>export_wiki()"]
```

图表来源
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)
- [api/services/wiki/tasks.py:212-359](file://api/services/wiki/tasks.py#L212-L359)
- [api/services/wiki/structure.py:21-52](file://api/services/wiki/structure.py#L21-L52)
- [api/services/wiki/structure.py:55-67](file://api/services/wiki/structure.py#L55-L67)
- [api/services/wiki/prompts.py:135-188](file://api/services/wiki/prompts.py#L135-L188)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [api/schemas/wiki.py:8-43](file://api/schemas/wiki.py#L8-L43)

章节来源
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)
- [api/services/wiki/tasks.py:212-359](file://api/services/wiki/tasks.py#L212-L359)
- [api/services/wiki/structure.py:21-52](file://api/services/wiki/structure.py#L21-L52)
- [api/services/wiki/structure.py:55-67](file://api/services/wiki/structure.py#L55-L67)
- [api/services/wiki/prompts.py:135-188](file://api/services/wiki/prompts.py#L135-L188)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [api/schemas/wiki.py:8-43](file://api/schemas/wiki.py#L8-L43)

## 核心组件
- 结构解析器：负责读取仓库文件树、检测默认分支、清洗并解析LLM返回的XML结构，构建WikiStructureModel
- 数据模型：WikiPage、WikiSection、WikiStructureModel、WikiCacheData等，用于前后端交互与缓存存储
- 任务编排器：TaskRegistry与WikiTask，管理任务生命周期、并发限制、重试与状态转换
- API路由：提供任务提交、列表、详情、SSE流、缓存读写、导出等接口
- 提示词模板：综合型与简洁型结构提示词，指导LLM输出结构化XML

章节来源
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [api/schemas/wiki.py:8-43](file://api/schemas/wiki.py#L8-L43)
- [api/services/wiki/tasks.py:73-138](file://api/services/wiki/tasks.py#L73-L138)
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)
- [api/services/wiki/prompts.py:135-188](file://api/services/wiki/prompts.py#L135-L188)

## 架构总览
整体流程如下：
- 前端或外部调用者通过POST /wiki/tasks提交任务
- 路由层创建WikiTask并提交到TaskRegistry
- 任务执行：索引（若不存在）→ 确定结构 → 生成页面 → 保存缓存
- 结构确定阶段：读取文件树与README，构建提示词，调用RAG聊天管线，解析XML结构
- 页面生成阶段：按页面并发生成内容，带重试与错误占位
- 结果持久化：写入WikiCacheData，供后续读取与导出

```mermaid
sequenceDiagram
participant Client as "调用方"
participant Router as "FastAPI路由"
participant Registry as "任务注册表"
participant Task as "WikiTask"
participant Structure as "结构解析器"
participant RAG as "RAG聊天管线"
participant Cache as "缓存服务"
Client->>Router : POST /wiki/tasks
Router->>Registry : submit(WikiTask, generate_repo_wiki)
Registry->>Task : create task
Task->>Task : status = INDEXING
Task->>Task : prepare_repo_index()
Task->>Task : status = DETERMINING_STRUCTURE
Task->>Structure : read_repo_file_tree() + detect_default_branch()
Structure-->>Task : file_tree, readme, branch
Task->>RAG : research_chat(build_structure_prompt(...))
RAG-->>Task : XML text
Task->>Structure : parse_wiki_structure(text, comprehensive)
Structure-->>Task : WikiStructureModel
Task->>Task : status = GENERATING
Task->>Task : _generate_pages(structure)
Task->>Cache : save_wiki_cache(...)
Task->>Task : status = COMPLETED
Router-->>Client : WikiTaskSubmitResult
```

图表来源
- [api/routers/wiki.py:234-244](file://api/routers/wiki.py#L234-L244)
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)
- [api/services/wiki/tasks.py:315-359](file://api/services/wiki/tasks.py#L315-L359)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

## 详细组件分析

### 结构解析器：从代码文件推断Wiki页面结构
- 读取文件树与README：遍历仓库目录，过滤隐藏目录与虚拟环境，优先读取README.md（大小写不敏感），失败时回退GBK解码
- 检测默认分支：通过git命令获取当前检出分支，未知时回退为main
- 解析XML结构：
  - 清理markdown围栏与控制字符，转义裸&以符合XML规范
  - 尝试严格XML解析；失败则使用正则回退，抽取page与section块
  - 处理截断响应：即使缺少闭合标签，也能恢复完整块
  - 综合模式解析sections与rootSections，非综合模式忽略sections
- 构建WikiStructureModel：填充id、title、description、pages、sections、rootSections

```mermaid
flowchart TD
Start(["开始"]) --> ReadTree["读取文件树与README"]
ReadTree --> Branch["检测默认分支"]
Branch --> Clean["清理文本：去围栏、去控制字符、转义裸&"]
Clean --> TryParse{"严格XML解析成功?"}
TryParse --> |是| BuildPages["解析page元素"]
TryParse --> |否| RegexPages["正则回退抽取page块"]
BuildPages --> Sections{"comprehensive?"}
RegexPages --> Sections
Sections --> |是| ParseSections["解析section与rootSections"]
Sections --> |否| SkipSections["跳过sections"]
ParseSections --> Model["构建WikiStructureModel"]
SkipSections --> Model
Model --> End(["结束"])
```

图表来源
- [api/services/wiki/structure.py:21-52](file://api/services/wiki/structure.py#L21-L52)
- [api/services/wiki/structure.py:55-67](file://api/services/wiki/structure.py#L55-L67)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

章节来源
- [api/services/wiki/structure.py:21-52](file://api/services/wiki/structure.py#L21-L52)
- [api/services/wiki/structure.py:55-67](file://api/services/wiki/structure.py#L55-L67)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

### 数据模型设计：WikiStructureModel与验证规则
- WikiPage：页面标识、标题、内容、相关文件路径、重要性、相关页面
- WikiSection：章节标识、标题、页面引用、子章节引用
- WikiStructureModel：整体Wiki的id、标题、描述、页面列表、章节列表、根章节列表
- WikiCacheData：缓存结构，包含WikiStructureModel、已生成页面字典、仓库信息、提供商与模型
- 验证规则：
  - importance归一化为high/medium/low
  - sections仅在comprehensive模式下解析
  - rootSections由未被引用的section组成
  - 截断与畸形XML通过正则回退保障可用性

```mermaid
classDiagram
class WikiPage {
+string id
+string title
+string content
+string[] filePaths
+string importance
+string[] relatedPages
}
class WikiSection {
+string id
+string title
+string[] pages
+string[] subsections
}
class WikiStructureModel {
+string id
+string title
+string description
+WikiPage[] pages
+WikiSection[] sections
+string[] rootSections
}
class WikiCacheData {
+WikiStructureModel wiki_structure
+dict~string,WikiPage~ generated_pages
+string repo_url
+RepoInfo repo
+string provider
+string model
}
WikiStructureModel --> WikiPage : "包含"
WikiStructureModel --> WikiSection : "包含"
WikiCacheData --> WikiStructureModel : "包含"
```

图表来源
- [api/schemas/wiki.py:8-43](file://api/schemas/wiki.py#L8-L43)
- [api/schemas/wiki.py:45-56](file://api/schemas/wiki.py#L45-L56)

章节来源
- [api/schemas/wiki.py:8-43](file://api/schemas/wiki.py#L8-L43)
- [api/schemas/wiki.py:45-56](file://api/schemas/wiki.py#L45-L56)

### 任务编排与页面生成：并发、重试与错误占位
- 任务注册表：维护任务字典、锁与信号量，限制并发仓库任务数量
- 任务状态机：PENDING → INDEXING → DETERMINING_STRUCTURE → GENERATING → COMPLETED/FAILED
- 页面生成：
  - 使用Semaphore限制每任务的页面并发数
  - 每个页面带重试次数，失败后返回错误占位内容
  - 更新current_page_ids与pages_done，便于SSE进度推送
- 保存缓存：写入WikiCacheData，移除token字段，确保安全性

```mermaid
stateDiagram-v2
[*] --> PENDING
PENDING --> INDEXING : "prepare_repo_index()"
INDEXING --> DETERMINING_STRUCTURE : "build prompt & call LLM"
DETERMINING_STRUCTURE --> GENERATING : "parse structure"
GENERATING --> COMPLETED : "all pages done"
GENERATING --> FAILED : "exception"
COMPLETED --> [*]
FAILED --> [*]
```

图表来源
- [api/services/wiki/tasks.py:73-138](file://api/services/wiki/tasks.py#L73-L138)
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

章节来源
- [api/services/wiki/tasks.py:73-138](file://api/services/wiki/tasks.py#L73-L138)
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

### API路由：任务提交、查询、SSE流与导出
- 提交任务：POST /wiki/tasks，返回created/joined/from_cache
- 任务列表：GET /wiki/tasks，支持active/completed筛选
- 任务详情：GET /wiki/tasks/{task_id}，返回WikiTaskStatus
- SSE流：GET /wiki/tasks/{task_id}/stream，推送progress/done/error事件
- 缓存操作：GET/DELETE /api/wiki_cache，支持授权码校验
- 导出：POST /export/wiki，支持markdown/json格式

```mermaid
sequenceDiagram
participant Client as "调用方"
participant Router as "FastAPI路由"
participant Registry as "任务注册表"
participant Stream as "SSE流"
Client->>Router : POST /wiki/tasks
Router->>Registry : submit(task)
Registry-->>Router : WikiTaskSubmitResult
Router-->>Client : Result
Client->>Router : GET /wiki/tasks/{task_id}/stream
Router->>Stream : event_stream()
loop 每秒
Stream-->>Client : event : progress
end
Stream-->>Client : event : done or error
```

图表来源
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)

章节来源
- [api/routers/wiki.py:234-319](file://api/routers/wiki.py#L234-L319)

### 提示词模板：综合型与简洁型结构
- 综合型：要求输出完整的sections与pages，包含Overview、System Architecture、Core Features等
- 简洁型：仅输出pages，忽略sections
- 模板指定XML格式，包含title、description、sections、pages等节点

章节来源
- [api/services/wiki/prompts.py:135-188](file://api/services/wiki/prompts.py#L135-L188)

## 依赖关系分析
- routers依赖services.tasks与schemas
- services.tasks依赖structure、prompts、repository、rag、content
- structure依赖config.iterate_files与schemas
- schemas依赖repo与pydantic

```mermaid
graph LR
Routers["routers/wiki.py"] --> Tasks["services/wiki/tasks.py"]
Tasks --> Structure["services/wiki/structure.py"]
Tasks --> Prompts["services/wiki/prompts.py"]
Tasks --> Schemas["schemas/wiki.py"]
Structure --> Schemas
Tasks --> Repo["repository.py"]
Tasks --> RAG["rag/pipeline.py"]
```

图表来源
- [api/routers/wiki.py:1-35](file://api/routers/wiki.py#L1-L35)
- [api/services/wiki/tasks.py:1-49](file://api/services/wiki/tasks.py#L1-L49)
- [api/services/wiki/structure.py:1-18](file://api/services/wiki/structure.py#L1-L18)
- [api/schemas/wiki.py:1-6](file://api/schemas/wiki.py#L1-L6)

章节来源
- [api/routers/wiki.py:1-35](file://api/routers/wiki.py#L1-L35)
- [api/services/wiki/tasks.py:1-49](file://api/services/wiki/tasks.py#L1-L49)
- [api/services/wiki/structure.py:1-18](file://api/services/wiki/structure.py#L1-L18)
- [api/schemas/wiki.py:1-6](file://api/schemas/wiki.py#L1-L6)

## 性能与并发
- 并发仓库任务：DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS，默认半CPU核数，最小1
- 页面并发：DEEPWIKI_WIKI_PAGE_CONCURRENCY，默认1（串行）
- 页面重试：DEEPWIKI_WIKI_PAGE_RETRIES，默认2次
- 任务TTL：DEEPWIKI_WIKI_TASK_TTL_SECONDS，默认300秒
- 优化建议：
  - 根据硬件调整并发参数
  - 对大型仓库启用更合理的页面并发
  - 监控日志中的警告与异常，定位解析失败原因

章节来源
- [api/services/wiki/tasks.py:59-70](file://api/services/wiki/tasks.py#L59-L70)
- [api/services/wiki/tasks.py:288-312](file://api/services/wiki/tasks.py#L288-L312)

## 配置与自定义规则
- 配置文件：generator.json、embedder.json、repo.json，位于api/config/
- 环境变量：
  - DEEPWIKI_CONFIG_DIR：自定义配置目录
  - DEEPWIKI_AUTH_MODE/DEEPWIKI_AUTH_CODE：授权模式
  - DEEPWIKI_MAX_CONCURRENT_WIKI_TASKS/WIKI_PAGE_CONCURRENCY/WIKI_PAGE_RETRIES/WIKI_TASK_TTL_SECONDS：并发与重试
- 自定义规则扩展：
  - 修改prompts.py中的结构提示词，调整sections与pages的组织策略
  - 在structure.py中扩展正则回退逻辑，适配更多畸形XML
  - 在tasks.py中调整并发与重试策略

章节来源
- [api/README.md:81-116](file://api/README.md#L81-L116)
- [api/services/wiki/tasks.py:59-70](file://api/services/wiki/tasks.py#L59-L70)
- [api/services/wiki/prompts.py:135-188](file://api/services/wiki/prompts.py#L135-L188)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

## 调试与排错指南
- 常见问题：
  - XML解析失败：检查是否包含<wiki_structure>，必要时查看正则回退日志
  - 截断响应：确认模型输出token限制，增加重试或减少复杂度
  - README读取失败：检查编码（UTF-8/GBK）与权限
- 调试工具：
  - 日志：get_logger记录警告与异常
  - 单元测试：test_wiki_structure.py覆盖解析、回退、实体解码等场景
- 建议：
  - 启用详细日志，观察parse_wiki_structure的警告
  - 使用本地仓库测试read_repo_file_tree与detect_default_branch
  - 通过SSE流观察任务进度与错误信息

章节来源
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [tests/backend/services/test_wiki_structure.py:41-199](file://tests/backend/services/test_wiki_structure.py#L41-L199)

## 结论
Wiki结构服务通过“文件树读取+LLM提示词+XML解析”的组合，实现了从代码仓库到结构化Wiki的高效生成。其设计强调鲁棒性（截断与畸形XML回退）、可扩展性（提示词与配置）与可观测性（日志与SSE）。在实际项目中，建议结合具体语言特性与项目布局，调整提示词与解析规则，以获得更准确的页面结构与内容。