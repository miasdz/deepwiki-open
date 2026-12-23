# Wiki提示词服务

<cite>
**本文引用的文件**
- [api/services/wiki/prompts.py](file://api/services/wiki/prompts.py)
- [api/services/wiki/content.py](file://api/services/wiki/content.py)
- [api/services/wiki/structure.py](file://api/services/wiki/structure.py)
- [api/services/wiki/tasks.py](file://api/services/wiki/tasks.py)
- [api/config/lang.json](file://api/config/lang.json)
- [api/config/repo.json](file://api/config/repo.json)
- [api/prompts.py](file://api/prompts.py)
- [api/chat/_prompts.py](file://api/chat/_prompts.py)
- [api/chat/_stream.py](file://api/chat/_stream.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与优化](#性能与优化)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：开发工作流与最佳实践](#附录开发工作流与最佳实践)

## 简介
本文件面向“Wiki提示词服务”，聚焦于提示词模板管理、变量替换机制、多语言支持、版本控制策略，以及提示词结构设计、上下文注入、动态内容生成。文档同时给出长上下文窗口处理、模型输出质量优化、测试与评估方法、A/B测试框架建议、常见陷阱与性能优化技巧，并梳理完整的提示词开发工作流程。

## 项目结构
后端Wiki提示词相关代码集中在 `api/services/wiki` 下，配合配置与通用提示词模块：
- 提示词构建器：`api/services/wiki/prompts.py`
- 内容后处理（引用链接解析）：`api/services/wiki/content.py`
- 仓库结构与XML解析：`api/services/wiki/structure.py`
- 任务编排与并发控制：`api/services/wiki/tasks.py`
- 多语言配置：`api/config/lang.json`
- 仓库过滤与扩展名配置：`api/config/repo.json`
- 通用RAG与聊天提示词：`api/prompts.py`
- 聊天提示词组装与流式客户端：`api/chat/_prompts.py`、`api/chat/_stream.py`

```mermaid
graph TB
subgraph "Wiki提示词服务"
P["提示词构建器<br/>api/services/wiki/prompts.py"]
C["内容后处理<br/>api/services/wiki/content.py"]
S["结构解析<br/>api/services/wiki/structure.py"]
T["任务编排<br/>api/services/wiki/tasks.py"]
L["多语言配置<br/>api/config/lang.json"]
R["仓库配置<br/>api/config/repo.json"]
end
subgraph "通用能力"
G["通用提示词<br/>api/prompts.py"]
CP["聊天提示词组装<br/>api/chat/_prompts.py"]
CS["流式客户端<br/>api/chat/_stream.py"]
end
T --> P
T --> S
T --> C
P --> L
S --> R
T --> G
T --> CP
CP --> CS
```

**图表来源**
- [api/services/wiki/prompts.py:1-261](file://api/services/wiki/prompts.py#L1-L261)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/config/lang.json:1-16](file://api/config/lang.json#L1-L16)
- [api/config/repo.json:1-174](file://api/config/repo.json#L1-L174)
- [api/prompts.py:1-266](file://api/prompts.py#L1-L266)
- [api/chat/_prompts.py:1-31](file://api/chat/_prompts.py#L1-L31)
- [api/chat/_stream.py:51-405](file://api/chat/_stream.py#L51-L405)

**章节来源**
- [api/services/wiki/prompts.py:1-261](file://api/services/wiki/prompts.py#L1-L261)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/config/lang.json:1-16](file://api/config/lang.json#L1-L16)
- [api/config/repo.json:1-174](file://api/config/repo.json#L1-L174)
- [api/prompts.py:1-266](file://api/prompts.py#L1-L266)
- [api/chat/_prompts.py:1-31](file://api/chat/_prompts.py#L1-L31)
- [api/chat/_stream.py:51-405](file://api/chat/_stream.py#L51-L405)

## 核心组件
- 提示词构建器：负责按页面主题、相关文件列表、目标语言拼装结构化提示词；提供“完整/精简”两种Wiki结构提示词模板。
- 内容后处理：将LLM输出的占位引用转换为真实仓库URL，规范化“相关文件”折叠块，兼容多种引用格式。
- 结构解析：读取仓库文件树与README，调用LLM返回XML结构，健壮解析并容错截断响应。
- 任务编排：驱动索引、结构确定、页面生成、缓存保存的全流程，包含并发限制、重试、TTL清理等。
- 多语言支持：集中维护语言名称映射与默认语言，贯穿提示词与结构生成。
- 通用提示词：RAG系统提示词、Deep Research迭代提示词、简单聊天提示词、Codemap两阶段提示词。
- 聊天提示词组装与流式客户端：统一组装system prompt与上下文，对接不同LLM提供商的流式接口。

**章节来源**
- [api/services/wiki/prompts.py:1-261](file://api/services/wiki/prompts.py#L1-L261)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/config/lang.json:1-16](file://api/config/lang.json#L1-L16)
- [api/prompts.py:1-266](file://api/prompts.py#L1-L266)
- [api/chat/_prompts.py:1-31](file://api/chat/_prompts.py#L1-L31)
- [api/chat/_stream.py:51-405](file://api/chat/_stream.py#L51-L405)

## 架构总览
Wiki提示词服务的端到端流程如下：
- 提交任务：创建WikiTask，注册到任务注册表，必要时复用缓存。
- 索引准备：若不存在则准备仓库索引。
- 结构确定：读取文件树与README，构造结构提示词，调用LLM，解析XML为WikiStructureModel。
- 页面生成：对每个页面构造页面提示词，通过研究聊天管道流式获取Markdown，去除围栏并执行引用解析。
- 结果保存：将结构与页面写入缓存，供后续查询或导出使用。

```mermaid
sequenceDiagram
participant Client as "调用方"
participant Registry as "任务注册表"
participant Task as "WikiTask"
participant Repo as "仓库索引"
participant Structure as "结构解析"
participant Prompts as "提示词构建器"
participant Chat as "研究聊天管道"
participant Content as "内容后处理"
Client->>Registry : 提交Wiki任务
Registry->>Task : 创建/复用任务
Task->>Repo : 检查/准备索引
Task->>Structure : 读取文件树+README
Structure-->>Task : 文件列表+README文本
Task->>Prompts : 构建结构提示词
Prompts-->>Task : 结构提示词
Task->>Chat : 发送结构提示词
Chat-->>Task : XML结构响应
Task->>Structure : 解析XML为WikiStructureModel
Task->>Prompts : 为每页构建页面提示词
Prompts-->>Task : 页面提示词
Task->>Chat : 流式生成页面Markdown
Chat-->>Task : Markdown片段
Task->>Content : 去围栏+解析引用
Content-->>Task : 标准化后的页面内容
Task->>Registry : 保存缓存并标记完成
```

**图表来源**
- [api/services/wiki/tasks.py:212-407](file://api/services/wiki/tasks.py#L212-L407)
- [api/services/wiki/structure.py:21-52](file://api/services/wiki/structure.py#L21-L52)
- [api/services/wiki/prompts.py:213-261](file://api/services/wiki/prompts.py#L213-L261)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)

## 详细组件分析

### 提示词构建器（页面与结构）
- 页面提示词：以“技术写作者/软件架构师”角色，要求基于给定“相关文件”生成Markdown，强制首行输出“相关文件”折叠块，强调Mermaid图、表格、代码片段、精确引用（Sources: [path:line]()）。
- 结构提示词：根据是否“完整模式”选择模板，要求返回XML结构，包含title/description、sections/pages及元数据（importance、related_pages、relevant_files）。
- 多语言：通过语言名称映射函数在提示词中注入目标语言，确保输出语言一致。

```mermaid
flowchart TD
Start(["开始"]) --> BuildPage["构建页面提示词<br/>build_page_prompt(title, file_links, language)"]
BuildPage --> InjectLang["注入目标语言<br/>language_name(language)"]
InjectLang --> Assemble["组装Markdown指令<br/>标题/章节/Mermaid/表格/引用"]
Assemble --> End(["结束"])
```

**图表来源**
- [api/services/wiki/prompts.py:25-132](file://api/services/wiki/prompts.py#L25-L132)
- [api/services/wiki/prompts.py:213-261](file://api/services/wiki/prompts.py#L213-L261)

**章节来源**
- [api/services/wiki/prompts.py:1-261](file://api/services/wiki/prompts.py#L1-L261)

### 内容后处理（引用链接解析）
- 目标：将LLM输出的空括号引用形式（如 `[path:line]()` 或 `[Sources: path:line]()`）解析为真实仓库URL，并规范化“相关文件”折叠块。
- 关键逻辑：
  - 针对GitHub/GitLab/BitBucket生成对应blob URL与行锚点。
  - 优先匹配已知文件路径，其次泛化匹配，最后回退到basename查找。
  - 剥离多余空括号，保证Markdown渲染正确。

```mermaid
flowchart TD
In(["输入Markdown"]) --> NormalizeDetails["重建<details>块<br/>基于已知文件列表"]
NormalizeDetails --> KnownCitations["解析已知文件的空引用<br/>[path:line]()"]
KnownCitations --> GenericCitations["解析泛化文件路径引用"]
GenericCitations --> PrefixedCitations["解析带前缀的Sources引用"]
PrefixedCitations --> Cleanup["清理冗余空括号"]
Cleanup --> Out(["输出标准化Markdown"])
```

**图表来源**
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)

**章节来源**
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)

### 结构解析（XML容错与分支检测）
- 读取仓库文件树与README，检测当前分支作为默认分支。
- 解析LLM返回的XML结构，严格解析失败时回退正则提取，支持截断响应的抢救逻辑。
- 输出WikiStructureModel，包含pages、sections、rootSections等字段。

```mermaid
flowchart TD
Start(["开始"]) --> ReadTree["读取文件树+README"]
ReadTree --> DetectBranch["检测默认分支"]
DetectBranch --> ParseXML["尝试严格XML解析"]
ParseXML --> |成功| ExtractPages["提取pages/sections"]
ParseXML --> |失败| RegexFallback["正则回退提取"]
RegexFallback --> ExtractPages
ExtractPages --> Model["构建WikiStructureModel"]
Model --> End(["结束"])
```

**图表来源**
- [api/services/wiki/structure.py:21-52](file://api/services/wiki/structure.py#L21-L52)
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)

**章节来源**
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)

### 任务编排（状态机与并发）
- 状态机：PENDING → INDEXING → DETERMINING_STRUCTURE → GENERATING → COMPLETED/FAILED。
- 并发控制：全局最大并发任务数（由环境变量决定），页面级并发可配置（默认串行）。
- 重试策略：单页失败最多重试N次，最终返回错误占位页面以保证整体任务完成。
- 缓存与TTL：任务完成后延迟清理，避免内存泄漏。

```mermaid
stateDiagram-v2
[*] --> PENDING
PENDING --> INDEXING : "准备索引"
INDEXING --> DETERMINING_STRUCTURE : "读取文件树+README"
DETERMINING_STRUCTURE --> GENERATING : "解析XML结构"
GENERATING --> COMPLETED : "所有页面生成完成"
GENERATING --> FAILED : "异常或重试耗尽"
COMPLETED --> [*]
FAILED --> [*]
```

**图表来源**
- [api/services/wiki/tasks.py:212-239](file://api/services/wiki/tasks.py#L212-L239)
- [api/services/wiki/tasks.py:268-312](file://api/services/wiki/tasks.py#L268-L312)

**章节来源**
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)

### 通用提示词与聊天组装
- RAG系统提示词：规定语言检测、Markdown格式、禁止围栏等规则。
- Deep Research迭代提示词：首轮/中间轮/末轮分别引导研究计划、更新与总结。
- 简单聊天提示词：直接回答，禁止前言与代码围栏。
- Codemap两阶段提示词：先生成骨架JSON，再填充guide与Mermaid图。
- 聊天提示词组装：统一拼接system prompt、上下文与用户query，适配不同LLM提供商的流式接口。

**章节来源**
- [api/prompts.py:1-266](file://api/prompts.py#L1-L266)
- [api/chat/_prompts.py:1-31](file://api/chat/_prompts.py#L1-L31)
- [api/chat/_stream.py:51-405](file://api/chat/_stream.py#L51-L405)

## 依赖关系分析
- 提示词构建器依赖多语言配置，确保语言名称映射一致。
- 任务编排依赖结构解析、提示词构建器、内容后处理与研究聊天管道。
- 内容后处理依赖仓库类型与默认分支信息，用于生成正确的URL与行锚点。
- 结构解析依赖仓库配置（文件过滤、扩展名）与Git命令。

```mermaid
graph LR
Lang["lang.json"] --> Prompts["prompts.py"]
RepoCfg["repo.json"] --> Structure["structure.py"]
Prompts --> Tasks["tasks.py"]
Structure --> Tasks
Content["content.py"] --> Tasks
Tasks --> Chat["_prompts.py / _stream.py"]
```

**图表来源**
- [api/config/lang.json:1-16](file://api/config/lang.json#L1-L16)
- [api/config/repo.json:1-174](file://api/config/repo.json#L1-L174)
- [api/services/wiki/prompts.py:1-261](file://api/services/wiki/prompts.py#L1-L261)
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/chat/_prompts.py:1-31](file://api/chat/_prompts.py#L1-L31)
- [api/chat/_stream.py:51-405](file://api/chat/_stream.py#L51-L405)

**章节来源**
- [api/config/lang.json:1-16](file://api/config/lang.json#L1-L16)
- [api/config/repo.json:1-174](file://api/config/repo.json#L1-L174)
- [api/services/wiki/prompts.py:1-261](file://api/services/wiki/prompts.py#L1-L261)
- [api/services/wiki/structure.py:1-250](file://api/services/wiki/structure.py#L1-L250)
- [api/services/wiki/tasks.py:1-407](file://api/services/wiki/tasks.py#L1-L407)
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/chat/_prompts.py:1-31](file://api/chat/_prompts.py#L1-L31)
- [api/chat/_stream.py:51-405](file://api/chat/_stream.py#L51-L405)

## 性能与优化
- 并发控制：通过环境变量设置全局Wiki任务并发上限与页面级并发度，避免资源争用。
- 重试预算：单页失败自动重试，降低瞬时错误影响，保障整体任务完成。
- 长上下文窗口：
  - 在聊天提示词组装中，当输入过大时降级为“无检索增强”提示，避免超出模型上下文限制。
  - 合理拆分文件树与README，仅注入必要上下文，减少token消耗。
- 输出质量优化：
  - 明确禁止Markdown围栏与前言，提升渲染一致性。
  - 强制结构化输出（XML/JSON），便于解析与校验。
  - 精确引用规范（Sources: [path:line]()），提高可追溯性。
- 缓存与TTL：任务完成后延迟清理，减少重复计算与内存占用。

**章节来源**
- [api/services/wiki/tasks.py:59-70](file://api/services/wiki/tasks.py#L59-L70)
- [api/services/wiki/tasks.py:268-312](file://api/services/wiki/tasks.py#L268-L312)
- [api/chat/_prompts.py:1-31](file://api/chat/_prompts.py#L1-L31)
- [api/prompts.py:1-266](file://api/prompts.py#L1-L266)

## 故障排查指南
- XML解析失败：
  - 现象：严格XML解析抛出异常。
  - 处理：回退正则提取，记录警告日志，尽量恢复pages/sections。
- 响应截断：
  - 现象：缺少闭合标签。
  - 处理：从打开标签到末尾进行抢救，附加合成闭合标签，继续解析。
- 引用未解析：
  - 现象：Markdown中出现空括号或未识别路径。
  - 处理：检查文件路径是否在已知列表中，确认仓库类型与默认分支是否正确。
- 任务失败：
  - 现象：任务状态为FAILED，error字段非空。
  - 处理：查看日志中的异常堆栈，检查索引准备、LLM调用与重试预算。

**章节来源**
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)
- [api/services/wiki/tasks.py:236-239](file://api/services/wiki/tasks.py#L236-L239)

## 结论
Wiki提示词服务通过模块化设计实现了提示词模板管理、变量替换、多语言支持与健壮的结构解析。任务编排层提供了并发控制、重试与缓存机制，结合内容后处理确保输出的一致性与可追溯性。通过明确的提示词约束与结构化输出，系统在长上下文窗口与模型输出质量方面具备良好表现。

## 附录：开发工作流与最佳实践

### 提示词模板组织方式
- 按职责划分：页面提示词、结构提示词、通用RAG/Research/Codemap提示词分离存放。
- 变量注入：通过函数参数（title、file_links、language等）注入上下文，避免硬编码。
- 多语言：集中维护语言名称映射，确保提示词与UI语言一致。

**章节来源**
- [api/services/wiki/prompts.py:1-261](file://api/services/wiki/prompts.py#L1-L261)
- [api/config/lang.json:1-16](file://api/config/lang.json#L1-L16)

### 变量替换机制
- 页面提示词：title、file_links、language作为变量，确保每个页面的上下文唯一。
- 结构提示词：owner、repo、file_tree、readme、comprehensive、language作为变量，控制结构粒度与语言。
- 内容后处理：file_paths与RepoUrlContext作为变量，驱动URL生成与引用解析。

**章节来源**
- [api/services/wiki/prompts.py:25-132](file://api/services/wiki/prompts.py#L25-L132)
- [api/services/wiki/prompts.py:213-261](file://api/services/wiki/prompts.py#L213-L261)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)

### 多语言支持
- 语言名称映射：集中定义，缺失时回退默认语言。
- 提示词注入：在页面与结构提示词中显式指定输出语言。
- 配置中心：lang.json维护支持的语言集合与默认值。

**章节来源**
- [api/services/wiki/prompts.py:7-23](file://api/services/wiki/prompts.py#L7-L23)
- [api/config/lang.json:1-16](file://api/config/lang.json#L1-L16)

### 版本控制策略
- 提示词变更：通过独立模块管理，便于评审与回滚。
- 结构解析：保留严格解析与正则回退，兼容历史响应格式。
- 任务状态：记录submitted_at与error，便于追踪版本与问题定位。

**章节来源**
- [api/services/wiki/structure.py:178-250](file://api/services/wiki/structure.py#L178-L250)
- [api/services/wiki/tasks.py:73-137](file://api/services/wiki/tasks.py#L73-L137)

### 提示词结构设计
- 页面结构：强制“相关文件”折叠块、H1/H2/H3层级、Mermaid图、表格、代码片段、精确引用。
- 结构输出：XML格式，包含title/description、sections/pages、importance、related_pages、relevant_files。
- 约束规则：禁止前言与围栏，直接输出内容，提升渲染一致性。

**章节来源**
- [api/services/wiki/prompts.py:25-132](file://api/services/wiki/prompts.py#L25-L132)
- [api/services/wiki/prompts.py:135-210](file://api/services/wiki/prompts.py#L135-L210)

### 上下文注入方法
- 文件树与README：作为结构提示词的输入，帮助LLM理解仓库全貌。
- 相关文件列表：作为页面提示词的输入，限定生成范围，提升准确性。
- 仓库配置：过滤无关文件与目录，减少噪声。

**章节来源**
- [api/services/wiki/structure.py:21-52](file://api/services/wiki/structure.py#L21-L52)
- [api/config/repo.json:1-174](file://api/config/repo.json#L1-L174)

### 动态内容生成策略
- 流式生成：通过研究聊天管道流式获取Markdown，降低等待时间。
- 重试与降级：单页失败重试，最终返回错误占位页面，保证整体完成。
- 后处理：去除围栏、解析引用，标准化输出。

**章节来源**
- [api/services/wiki/tasks.py:268-312](file://api/services/wiki/tasks.py#L268-L312)
- [api/services/wiki/tasks.py:371-407](file://api/services/wiki/tasks.py#L371-L407)

### 为不同项目类型定制提示词
- 仓库类型：local/github/gitlab/bitbucket，影响URL生成与行锚点。
- 代码与文档扩展名：通过配置过滤，仅注入相关上下文。
- 语言与受众：在提示词中指定目标语言与风格（如开发者受众）。

**章节来源**
- [api/services/wiki/content.py:15-52](file://api/services/wiki/content.py#L15-L52)
- [api/config/repo.json:150-174](file://api/config/repo.json#L150-L174)

### 处理长上下文窗口
- 输入裁剪：仅注入必要文件树与README，避免过大上下文。
- 降级策略：当输入过大时，切换为无检索增强提示，确保不超上下文限制。
- 分步生成：先结构后页面，逐步缩小上下文范围。

**章节来源**
- [api/chat/_prompts.py:1-31](file://api/chat/_prompts.py#L1-L31)
- [api/services/wiki/tasks.py:315-358](file://api/services/wiki/tasks.py#L315-L358)

### 优化AI模型输出质量
- 明确约束：禁止前言与围栏，直接输出内容。
- 结构化输出：XML/JSON格式，便于解析与校验。
- 精确引用：强制Sources格式，提升可追溯性。
- 语言一致：在提示词中显式指定输出语言。

**章节来源**
- [api/prompts.py:1-266](file://api/prompts.py#L1-L266)
- [api/services/wiki/prompts.py:25-132](file://api/services/wiki/prompts.py#L25-L132)

### 提示词测试工具
- 单元测试：针对内容后处理的纯函数进行测试，覆盖引用解析与折叠块规范化。
- 集成测试：验证任务状态机、索引准备、结构解析与页面生成全流程。
- 回归测试：对比前后版本输出，确保提示词变更不影响稳定性。

**章节来源**
- [api/services/wiki/content.py:1-168](file://api/services/wiki/content.py#L1-L168)
- [api/services/wiki/tasks.py:212-407](file://api/services/wiki/tasks.py#L212-L407)

### 效果评估方法
- 指标：页面覆盖率、引用准确率、Mermaid图有效性、语言一致性。
- 抽样评估：随机抽取页面，人工校验内容与引用。
- A/B测试：对比不同提示词版本的输出质量与耗时。

**章节来源**
- [api/services/wiki/prompts.py:25-132](file://api/services/wiki/prompts.py#L25-L132)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)

### A/B测试框架建议
- 实验分组：按仓库或语言维度分组，分配不同提示词版本。
- 指标采集：记录生成耗时、token消耗、引用准确率、用户反馈。
- 结果分析：统计显著性检验，选择最优版本。

[本节为概念性指导，不直接分析具体文件]

### 最佳实践指南
- 保持提示词简洁明确，避免歧义。
- 使用结构化输出，便于解析与校验。
- 精确引用，提升可追溯性。
- 多语言支持，确保输出语言一致。
- 并发与重试，提升鲁棒性。

[本节为概念性指导，不直接分析具体文件]

### 常见陷阱避免
- 忽略Markdown围栏：导致渲染异常。
- 引用格式错误：无法解析为URL。
- 上下文过大：触发降级或失败。
- 语言不一致：输出与预期不符。

**章节来源**
- [api/prompts.py:1-266](file://api/prompts.py#L1-L266)
- [api/services/wiki/content.py:100-168](file://api/services/wiki/content.py#L100-L168)

### 性能优化技巧
- 调整并发与重试参数，平衡吞吐与稳定性。
- 裁剪上下文，减少token消耗。
- 利用缓存，避免重复计算。
- 流式生成，降低等待时间。

**章节来源**
- [api/services/wiki/tasks.py:59-70](file://api/services/wiki/tasks.py#L59-L70)
- [api/services/wiki/tasks.py:268-312](file://api/services/wiki/tasks.py#L268-L312)

### 完整的提示词开发工作流程
- 需求分析：明确页面主题、相关文件、目标语言。
- 提示词编写：构建页面与结构提示词，注入变量。
- 本地测试：运行任务，检查输出与引用。
- 集成测试：验证全流程，确保状态机正确。
- 上线发布：灰度发布，监控指标，收集反馈。
- 持续优化：根据评估结果迭代提示词。

[本节为概念性指导，不直接分析具体文件]