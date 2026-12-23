# 代码地图API接口

<cite>
**本文档引用的文件**
- [api/routers/codemap.py](file://api/routers/codemap.py)
- [api/schemas/codemap.py](file://api/schemas/codemap.py)
- [api/services/codemap.py](file://api/services/codemap.py)
- [api/prompts.py](file://api/prompts.py)
- [src/components/CodeMap.tsx](file://src/components/CodeMap.tsx)
- [src/components/Mermaid.tsx](file://src/components/Mermaid.tsx)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与缓存](#性能与缓存)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：API规范与调用示例](#附录api规范与调用示例)

## 简介
本文件面向“代码地图（Codemap）”功能的API使用者与维护者，系统性说明：
- 代码结构、数据模型与处理流程
- 架构图与依赖可视化
- Mermaid图表生成与渲染配置
- 交互式代码导航与实时预览
- 质量分析与复杂度评估的扩展点
- API调用示例、样式定制与导出格式
- 性能优化策略、缓存机制与大项目处理方案

## 项目结构
后端采用FastAPI路由与服务分离设计；前端使用React组件进行实时展示与Mermaid渲染。关键路径如下：
- 路由层：WebSocket与HTTP流式接口暴露
- 服务层：RAG检索、LLM两阶段生成、NDJSON事件流
- 模式层：Pydantic数据模型定义
- 提示词：骨架与富化两阶段的Prompt模板
- 前端：进度状态机、引用跳转、Mermaid渲染

```mermaid
graph TB
subgraph "后端"
R["路由: codemap.py"] --> S["服务: services/codemap.py"]
S --> P["提示词: prompts.py"]
S --> M["模型配置: config.get_model_config()"]
S --> C["RAG检索: api.rag.RAG"]
end
subgraph "前端"
CM["组件: CodeMap.tsx"] --> MM["组件: Mermaid.tsx"]
end
Client["客户端"] --> |WebSocket / HTTP NDJSON| R
R --> |事件流| Client
Client --> |点击引用| R
R --> |读取仓库文件| S
S --> |NDJSON事件| Client
Client --> |Mermaid源码| MM
```

**图示来源**
- [api/routers/codemap.py:14-69](file://api/routers/codemap.py#L14-L69)
- [api/services/codemap.py:220-308](file://api/services/codemap.py#L220-L308)
- [api/prompts.py:194-266](file://api/prompts.py#L194-L266)
- [src/components/CodeMap.tsx:1-159](file://src/components/CodeMap.tsx#L1-L159)
- [src/components/Mermaid.tsx:361-413](file://src/components/Mermaid.tsx#L361-L413)

**章节来源**
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [api/services/codemap.py:1-308](file://api/services/codemap.py#L1-L308)
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)
- [api/prompts.py:194-266](file://api/prompts.py#L194-L266)
- [src/components/CodeMap.tsx:1-159](file://src/components/CodeMap.tsx#L1-L159)
- [src/components/Mermaid.tsx:361-413](file://src/components/Mermaid.tsx#L361-L413)

## 核心组件
- 路由层
  - WebSocket端点：接收请求并转发NDJSON事件
  - HTTP流式端点：以application/x-ndjson返回事件流
  - 文件读取端点：安全读取克隆仓库中的文件内容
- 服务层
  - 两阶段LLM生成：先骨架后富化（指南+Mermaid）
  - RAG检索上下文格式化与片段定位
  - 引用落位：基于真实源码修正行号
- 模式层
  - CodeMapRequest、CodeMapSection、CodeMapStep、CodeMapCitation、CodeMap
- 前端
  - CodeMap：三阶段进度、步骤卡片、引用芯片、Mermaid嵌入
  - Mermaid：渲染SVG、错误回退、全屏查看

**章节来源**
- [api/routers/codemap.py:14-69](file://api/routers/codemap.py#L14-L69)
- [api/services/codemap.py:220-308](file://api/services/codemap.py#L220-L308)
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)
- [src/components/CodeMap.tsx:1-159](file://src/components/CodeMap.tsx#L1-L159)
- [src/components/Mermaid.tsx:361-413](file://src/components/Mermaid.tsx#L361-L413)

## 架构总览
整体流程分为三个阶段：
- 分析阶段：RAG检索相关片段，构造上下文
- 初始骨架：生成结构化CodeMap（章节、步骤、引用）
- 富化阶段：为每个章节补充指南文本与Mermaid图源码
- 落地校验：根据真实源码修正引用行号
- 输出：NDJSON事件流包含进度与最终结果

```mermaid
sequenceDiagram
participant C as "客户端"
participant W as "WebSocket/HTTP路由"
participant SV as "服务generate_codemap"
participant RAG as "RAG检索"
participant LLM as "LLM(两阶段)"
participant FS as "文件系统"
C->>W : 发送CodeMapRequest(JSON)
W->>SV : 触发generate_codemap()
SV->>RAG : aprepare_retriever + acall(question)
RAG-->>SV : documents[]
SV->>SV : _format_context(documents)
SV->>LLM : 阶段1 骨架Prompt
LLM-->>SV : JSON骨架(CodeMap)
SV->>LLM : 阶段2 富化Prompt(含骨架)
LLM-->>SV : 富化后的CodeMap(guide/diagram)
SV->>FS : 读取源码片段定位行号
FS-->>SV : 文本
SV-->>W : NDJSON事件(phase/start, phase/done, codemap, done)
W-->>C : 推送事件流
```

**图示来源**
- [api/routers/codemap.py:14-49](file://api/routers/codemap.py#L14-L49)
- [api/services/codemap.py:220-308](file://api/services/codemap.py#L220-L308)
- [api/prompts.py:194-266](file://api/prompts.py#L194-L266)

## 详细组件分析

### 路由层：codemap.py
- WebSocket /ws/codemap
  - 接收JSON请求，循环转发NDJSON事件
  - 断连与异常时关闭连接或上报错误事件
- POST /codemap/stream
  - 将异步生成器作为StreamingResponse返回
- GET /codemap/file
  - 安全读取仓库内文件，防止路径穿越

```mermaid
flowchart TD
A["收到WS/HTTP请求"] --> B{"类型?"}
B --> |WebSocket| C["accept()并receive_json()"]
C --> D["迭代generate_codemap()事件"]
D --> E["send_text(event)"]
B --> |HTTP| F["StreamingResponse(generate_codemap())"]
G["GET /codemap/file"] --> H["read_repo_file()"]
H --> I["返回{file_path,content}"]
```

**图示来源**
- [api/routers/codemap.py:14-69](file://api/routers/codemap.py#L14-L69)

**章节来源**
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)

### 服务层：services/codemap.py
- generate_codemap(request)
  - Phase 1a：RAG检索，格式化上下文
  - Phase 1b：骨架生成（sections/steps/citations）
  - Phase 2：富化（guide/diagram），失败降级保留骨架
  - 落地校验：_ground_citations修正行号
  - 输出：NDJSON事件（phase/codemap/done）
- 辅助函数
  - _generate_json/_extract_json/_repair_json：健壮解析LLM输出
  - _locate_snippet：基于片段在源码中定位行号
  - read_repo_file：安全读取仓库文件

```mermaid
flowchart TD
Start(["进入generate_codemap"]) --> P1A["Phase 1a: RAG检索"]
P1A --> P1B["Phase 1b: 骨架生成"]
P1B --> P2["Phase 2: 富化(guide/diagram)"]
P2 --> Ground["落地校验: 修正引用行号"]
Ground --> Emit["输出NDJSON事件"]
Emit --> End(["结束"])
```

**图示来源**
- [api/services/codemap.py:220-308](file://api/services/codemap.py#L220-L308)

**章节来源**
- [api/services/codemap.py:1-308](file://api/services/codemap.py#L1-L308)

### 模式层：schemas/codemap.py
- CodeMapRequest：携带仓库URL、类型、问题等
- CodeMap：标题、摘要、章节列表
- CodeMapSection：id/title/guide/diagram/steps
- CodeMapStep：id/label/code/citation
- CodeMapCitation：file_path/start_line/end_line/snippet

```mermaid
classDiagram
class CodeMapRequest {
+repo_url
+type
+question
}
class CodeMap {
+title
+summary
+sections
}
class CodeMapSection {
+id
+title
+guide
+diagram
+steps
}
class CodeMapStep {
+id
+label
+code
+citation
}
class CodeMapCitation {
+file_path
+start_line
+end_line
+snippet
}
CodeMapRequest --> CodeMap : "生成"
CodeMap --> CodeMapSection : "包含"
CodeMapSection --> CodeMapStep : "包含"
CodeMapStep --> CodeMapCitation : "引用"
```

**图示来源**
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

**章节来源**
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

### 提示词：prompts.py
- CODEMAP_SKELETON_PROMPT：要求输出严格JSON骨架，包含章节、步骤与引用
- CODEMAP_ENRICH_PROMPT：在骨架基础上填充guide与Mermaid diagram源码

**章节来源**
- [api/prompts.py:194-266](file://api/prompts.py#L194-L266)

### 前端：CodeMap.tsx 与 Mermaid.tsx
- CodeMap.tsx
  - 三阶段进度状态机（analyzing/initial_codemap/diagrams）
  - 步骤卡片、引用芯片（点击触发onCitationClick）
  - 集成Mermaid组件渲染section.diagram
- Mermaid.tsx
  - 直接调用mermaid.render生成SVG
  - 暗色主题适配
  - 错误回退显示语法错误与源码

```mermaid
flowchart TD
U["用户点击引用芯片"] --> V["onCitationClick(citation)"]
V --> W["调用后端GET /codemap/file获取源码"]
W --> X["前端高亮对应行范围"]
Y["收到section.diagram"] --> Z["Mermaid渲染SVG"]
Z --> AA["支持全屏/错误回退"]
```

**图示来源**
- [src/components/CodeMap.tsx:1-159](file://src/components/CodeMap.tsx#L1-L159)
- [src/components/Mermaid.tsx:361-413](file://src/components/Mermaid.tsx#L361-L413)
- [api/routers/codemap.py:52-69](file://api/routers/codemap.py#L52-L69)

**章节来源**
- [src/components/CodeMap.tsx:1-159](file://src/components/CodeMap.tsx#L1-L159)
- [src/components/Mermaid.tsx:361-413](file://src/components/Mermaid.tsx#L361-L413)

## 依赖关系分析
- 路由依赖服务层的事件生成器
- 服务层依赖RAG检索、模型配置、提示词模板
- 前端依赖后端NDJSON事件与文件读取接口
- Mermaid渲染在前端完成，服务端仅产出Mermaid源码

```mermaid
graph LR
Router["routers/codemap.py"] --> Service["services/codemap.py"]
Service --> Prompts["prompts.py"]
Service --> RAG["RAG检索"]
Service --> Config["get_model_config()"]
Front["CodeMap.tsx"] --> Router
Front --> Mermaid["Mermaid.tsx"]
```

**图示来源**
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [api/services/codemap.py:1-308](file://api/services/codemap.py#L1-L308)
- [api/prompts.py:194-266](file://api/prompts.py#L194-L266)
- [src/components/CodeMap.tsx:1-159](file://src/components/CodeMap.tsx#L1-L159)
- [src/components/Mermaid.tsx:361-413](file://src/components/Mermaid.tsx#L361-L413)

**章节来源**
- [api/routers/codemap.py:1-69](file://api/routers/codemap.py#L1-L69)
- [api/services/codemap.py:1-308](file://api/services/codemap.py#L1-L308)
- [api/prompts.py:194-266](file://api/prompts.py#L194-L266)
- [src/components/CodeMap.tsx:1-159](file://src/components/CodeMap.tsx#L1-L159)
- [src/components/Mermaid.tsx:361-413](file://src/components/Mermaid.tsx#L361-L413)

## 性能与缓存
- 流式输出：NDJSON事件使UI可渐进渲染，降低首屏等待
- 重试与修复：_generate_json对LLM JSON输出进行最多3次尝试，配合_repair_json修复常见语法问题
- 降级策略：富化阶段失败不阻断，保留骨架确保可用性
- 大项目处理：
  - RAG按文件分组上下文，避免一次性注入过多文本
  - 通过excluded/included参数控制扫描范围
  - 文件读取使用安全路径校验，避免IO瓶颈与越权访问
- 前端渲染：
  - Mermaid按需渲染，错误时回退显示源码
  - 暗色主题切换不影响渲染逻辑

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
- WebSocket断开：路由捕获WebSocketDisconnect并记录日志
- 生成异常：捕获异常后发送error事件，HTTP端点返回500
- JSON解析失败：记录警告并重试，必要时抛出错误
- 文件读取失败：404/400/500分别对应未找到、参数错误或内部错误
- Mermaid渲染错误：前端捕获错误并显示语法错误与源码

**章节来源**
- [api/routers/codemap.py:14-69](file://api/routers/codemap.py#L14-L69)
- [api/services/codemap.py:47-67](file://api/services/codemap.py#L47-L67)
- [api/services/codemap.py:288-308](file://api/services/codemap.py#L288-L308)
- [src/components/Mermaid.tsx:384-399](file://src/components/Mermaid.tsx#L384-L399)

## 结论
该API提供端到端的代码地图生成能力：从RAG检索到两阶段LLM生成，再到NDJSON流式输出与前端实时渲染。通过严格的数据模型、健壮的JSON解析与降级策略，以及安全的文件读取，系统在大项目场景下具备可用性与鲁棒性。Mermaid源码由服务端产出、前端渲染，便于自定义样式与交互。

[本节为总结，不直接分析具体文件]

## 附录：API规范与调用示例

### 接口清单
- WebSocket
  - 路径：/ws/codemap
  - 协议：WebSocket
  - 消息：
    - 入参：CodeMapRequest(JSON)
    - 出参：NDJSON事件（phase/codemap/done/error）
- HTTP流式
  - 方法：POST
  - 路径：/codemap/stream
  - Content-Type：application/json
  - Accept：application/x-ndjson
  - 响应体：NDJSON事件流
- 文件读取
  - 方法：GET
  - 路径：/codemap/file?repo_url=...&file_path=...&type=github
  - 响应：{file_path, content}

**章节来源**
- [api/routers/codemap.py:14-69](file://api/routers/codemap.py#L14-L69)

### 数据模型
- CodeMapRequest：包含仓库URL、类型、语言、问题、可选的包含/排除文件与目录
- CodeMap：标题、摘要、章节列表
- CodeMapSection：id、title、guide、diagram、steps
- CodeMapStep：id、label、code、citation
- CodeMapCitation：file_path、start_line、end_line、snippet

**章节来源**
- [api/schemas/codemap.py:1-63](file://api/schemas/codemap.py#L1-L63)

### 流程图：NDJSON事件序列
```mermaid
flowchart TD
E1["phase: analyzing start"] --> E2["phase: analyzing done (chunk_count)"]
E2 --> E3["phase: initial_codemap start"]
E3 --> E4["phase: initial_codemap done (section_count)"]
E4 --> E5["phase: diagrams start"]
E5 --> E6["phase: diagrams done (degraded?)"]
E6 --> E7["codemap: {data: CodeMap}"]
E7 --> E8["done"]
```

**图示来源**
- [api/services/codemap.py:220-308](file://api/services/codemap.py#L220-L308)

### 调用示例（概念性）
- WebSocket
  - 连接/ws/codemap
  - 发送CodeMapRequest(JSON)
  - 监听NDJSON事件，逐步渲染进度与结果
- HTTP流式
  - POST /codemap/stream，Content-Type: application/json
  - 逐行消费application/x-ndjson，更新UI
- 文件读取
  - GET /codemap/file?repo_url=...&file_path=...&type=github
  - 用于点击引用时加载源码并高亮行范围

[本节为概念性示例，不直接粘贴代码]

### 样式与导出
- 样式定制
  - Mermaid SVG可在前端替换data-theme属性以适配暗色主题
  - 前端组件已内置暗色主题处理
- 导出格式
  - 服务端输出CodeMap JSON（可通过NDJSON的codemap事件获取）
  - 前端可将CodeMap JSON持久化为Markdown或HTML报告

**章节来源**
- [src/components/Mermaid.tsx:374-378](file://src/components/Mermaid.tsx#L374-L378)
- [api/services/codemap.py:306-308](file://api/services/codemap.py#L306-L308)

### 质量分析与复杂度评估（扩展点）
- 当前服务层未内置复杂度指标计算，但可在富化阶段扩展Prompt，要求模型输出额外字段（如复杂度评分、技术债务标记）
- 建议在CodeMapSection或CodeMapStep中新增可选字段，并在前端增加可视化面板展示

[本节为扩展建议，不直接分析具体文件]