# 核心UI组件

<cite>
**本文引用的文件**   
- [ConfigurationModal.tsx](file://src/components/ConfigurationModal.tsx)
- [CodeViewer.tsx](file://src/components/CodeViewer.tsx)
- [Markdown.tsx](file://src/components/Markdown.tsx)
- [Mermaid.tsx](file://src/components/Mermaid.tsx)
- [Ask.tsx](file://src/components/Ask.tsx)
- [UserSelector.tsx](file://src/components/UserSelector.tsx)
- [TokenInput.tsx](file://src/components/TokenInput.tsx)
- [LanguageContext.tsx](file://src/contexts/LanguageContext.tsx)
- [websocketClient.ts](file://src/utils/websocketClient.ts)
- [i18n.ts](file://src/i18n.ts)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [组件详细分析](#组件详细分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与优化建议](#性能与优化建议)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)

## 简介
本文件面向 DeepWiki-Open 前端的核心 UI 组件，系统性说明各组件的职责、属性接口、事件处理、样式定制方式，以及组合使用示例、最佳实践和性能优化建议。重点覆盖以下组件：
- ConfigurationModal：配置模态框，用于仓库、语言、模型、平台令牌、文件过滤等设置
- CodeViewer：代码查看器，支持按文件标签切换、行范围高亮与滚动定位
- Markdown：Markdown 渲染器，集成语法高亮、数学公式、表格、Mermaid 图表
- Mermaid：图表渲染组件，支持全屏预览、缩放、暗色主题适配
- Ask：对话组件，支持快速问答、深度研究、基于代码的 Codemap 模式，并联动 CodeViewer

## 项目结构
前端核心 UI 位于 src/components 下，配合国际化上下文 LanguageContext、WebSocket 客户端 utils/websocketClient.ts 以及 i18n.ts 完成多语言与消息流。

```mermaid
graph TB
subgraph "UI 组件"
CM["ConfigurationModal<br/>配置模态框"]
CV["CodeViewer<br/>代码查看器"]
MD["Markdown<br/>Markdown 渲染器"]
MM["Mermaid<br/>图表组件"]
ASK["Ask<br/>对话组件"]
US["UserSelector<br/>模型选择器"]
TI["TokenInput<br/>令牌输入"]
end
subgraph "上下文与工具"
LC["LanguageContext<br/>国际化上下文"]
WS["websocketClient<br/>聊天/Codemap WebSocket"]
I18N["i18n.ts<br/>语言清单与加载"]
end
CM --> US
CM --> TI
ASK --> MD
ASK --> WS
MD --> MM
ASK --> CV
CM --> LC
ASK --> LC
LC --> I18N
```

**图示来源**
- [ConfigurationModal.tsx:1-299](file://src/components/ConfigurationModal.tsx#L1-L299)
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)
- [Markdown.tsx:1-212](file://src/components/Markdown.tsx#L1-L212)
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)
- [Ask.tsx:1-800](file://src/components/Ask.tsx#L1-L800)
- [UserSelector.tsx:1-523](file://src/components/UserSelector.tsx#L1-L523)
- [TokenInput.tsx:1-109](file://src/components/TokenInput.tsx#L1-L109)
- [LanguageContext.tsx:1-210](file://src/contexts/LanguageContext.tsx#L1-L210)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)
- [i18n.ts:1-15](file://src/i18n.ts#L1-L15)

**章节来源**
- [ConfigurationModal.tsx:1-299](file://src/components/ConfigurationModal.tsx#L1-L299)
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)
- [Markdown.tsx:1-212](file://src/components/Markdown.tsx#L1-L212)
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)
- [Ask.tsx:1-800](file://src/components/Ask.tsx#L1-L800)
- [UserSelector.tsx:1-523](file://src/components/UserSelector.tsx#L1-L523)
- [TokenInput.tsx:1-109](file://src/components/TokenInput.tsx#L1-L109)
- [LanguageContext.tsx:1-210](file://src/contexts/LanguageContext.tsx#L1-L210)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)
- [i18n.ts:1-15](file://src/i18n.ts#L1-L15)

## 核心组件
本节概述每个核心组件的功能、关键属性、事件与样式定制点。

- ConfigurationModal（配置模态框）
  - 功能：集中管理仓库信息、Wiki 语言、Wiki 类型（综合/精简）、模型提供者与模型、平台令牌、文件过滤（包含/排除目录与文件）、授权码输入与提交
  - 关键属性：isOpen、onClose、repositoryInput、selectedLanguage/setSelectedLanguage、supportedLanguages、isComprehensiveView/setIsComprehensiveView、provider/setProvider、model/setModel、isCustomModel/setIsCustomModel、customModel/setCustomModel、selectedPlatform/setSelectedPlatform、accessToken/setAccessToken、excludedDirs/excludedFiles/includedDirs/includedFiles 及对应 setter、onSubmit、isSubmitting、authRequired/authCode/setAuthCode/isAuthLoading
  - 事件：关闭、提交生成 Wiki、切换 Wiki 类型、切换模型/自定义模型、切换平台、展开/收起令牌区、输入授权码
  - 样式：通过 CSS 变量 --card-bg、--border-color、--accent-primary、--foreground、--muted、--background 等进行主题适配；按钮与输入框聚焦边框使用 accent-primary

- CodeViewer（代码查看器）
  - 功能：以标签页形式展示多个文件，根据 target 高亮并滚动到指定行范围
  - 关键属性：isOpen、repoUrl、repoType、token、files、target、onSelectFile
  - 事件：点击标签切换文件、自动滚动到锚点行
  - 样式：头部标签高亮、面包屑路径显示、行号与高亮背景色

- Markdown（Markdown 渲染器）
  - 功能：渲染 GFM、数学公式、原始 HTML、KaTeX 公式、代码块（含复制按钮）、Mermaid 图表
  - 关键属性：content
  - 事件：代码块复制按钮触发剪贴板写入
  - 样式：段落、标题、列表、链接、引用、表格、代码块、内联代码均提供 Tailwind 类；深色模式通过 dark: 前缀适配

- Mermaid（图表组件）
  - 功能：渲染 mermaid 图表，支持全屏预览、缩放控制、暗色主题注入 data-theme="dark"
  - 关键属性：chart、className、zoomingEnabled
  - 事件：点击图表进入全屏；全屏模式下 ESC 关闭、点击外部区域关闭、缩放按钮
  - 样式：内置 themeCSS 定义节点、边、文本、序列图样式，并提供暗色覆盖

- Ask（对话组件）
  - 功能：统一对话入口，支持三种模式：Fast、Deep Research、Codemap；维护历史会话、研究阶段导航、下载响应、与后端 WebSocket 通信；在 Codemap 模式下联动 CodeViewer 打开引用文件与行范围
  - 关键属性：repoInfo、provider/model/isCustomModel/customModel/language、onRef、onOpenCodeViewer、onCloseCodeViewer
  - 事件：提交问题、切换模式、继续深度研究、阶段导航、下载响应、点击引用跳转代码查看器
  - 状态：conversationHistory、conversationTurns、researchStages、currentStageIndex、codemapData、codemapPhaseStatus、isLoading 等

- UserSelector（模型选择器）
  - 功能：从后端 /api/models/config 获取 provider 与 model 列表，支持自定义模型开关、高级选项（包含/排除目录与文件），默认值展示
  - 关键属性：provider/setProvider、model/setModel、isCustomModel/setIsCustomModel、customModel/setCustomModel、showFileFilters、excludedDirs/excludedFiles/includedDirs/includedFiles 及 setter
  - 事件：切换 provider、切换模型、切换自定义模型、展开/收起高级选项、切换过滤模式、查看默认值

- TokenInput（令牌输入）
  - 功能：选择平台（GitHub/GitLab/Bitbucket）并输入访问令牌，支持折叠/展开与平台切换限制
  - 关键属性：selectedPlatform/setSelectedPlatform、accessToken/setAccessToken、showTokenSection、onToggleTokenSection、allowPlatformChange

- LanguageContext（国际化上下文）
  - 功能：检测浏览器语言、读取 localStorage、动态加载 messages、暴露 language/messages/supportedLanguages/setLanguage
  - 事件：setLanguage 更新当前语言并持久化

- websocketClient（WebSocket 客户端）
  - 功能：构建聊天与 Codemap 的 WebSocket URL，封装 createChatWebSocket 与 createCodemapWebSocket，解析 NDJSON 事件流，提供 closeWebSocket
  - 接口：ChatCompletionRequest、CodemapRequest、CodemapEvent、CodemapHandlers 等

**章节来源**
- [ConfigurationModal.tsx:1-299](file://src/components/ConfigurationModal.tsx#L1-L299)
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)
- [Markdown.tsx:1-212](file://src/components/Markdown.tsx#L1-L212)
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)
- [Ask.tsx:1-800](file://src/components/Ask.tsx#L1-L800)
- [UserSelector.tsx:1-523](file://src/components/UserSelector.tsx#L1-L523)
- [TokenInput.tsx:1-109](file://src/components/TokenInput.tsx#L1-L109)
- [LanguageContext.tsx:1-210](file://src/contexts/LanguageContext.tsx#L1-L210)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)

## 架构总览
下图展示了核心组件之间的交互关系与数据流向，包括对话流、Codemap 流、代码查看器联动与国际化上下文。

```mermaid
sequenceDiagram
participant U as "用户"
participant A as "Ask 组件"
participant W as "websocketClient"
participant S as "后端服务"
participant C as "CodeViewer 组件"
participant M as "Markdown 组件"
participant MM as "Mermaid 组件"
U->>A : 输入问题/选择模式(Fast/Deep/Codemap)
A->>W : 创建聊天或 Codemap WebSocket
W->>S : 发送请求(JSON/NDJSON)
S-->>W : 流式返回(消息/阶段/数据)
W-->>A : onMessage/onEvent 回调
A->>A : 更新 response/researchStages/codemapData
A->>C : 在 Codemap 引用处打开文件与行范围
A->>M : 渲染 Markdown(含 Mermaid)
M->>MM : 渲染 mermaid 代码块
MM-->>U : 显示图表(可全屏/缩放)
```

**图示来源**
- [Ask.tsx:1-800](file://src/components/Ask.tsx#L1-L800)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)
- [Markdown.tsx:1-212](file://src/components/Markdown.tsx#L1-L212)
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)

## 组件详细分析

### ConfigurationModal 配置模态框
- 职责
  - 聚合仓库、语言、Wiki 类型、模型、平台令牌、文件过滤、授权码等配置项
  - 调用 UserSelector 与 TokenInput 子组件
  - 提供表单提交与加载状态
- 关键属性与事件
  - isOpen/onClose：控制模态可见性
  - repositoryInput：只读显示仓库地址
  - selectedLanguage/setSelectedLanguage、supportedLanguages：语言下拉
  - isComprehensiveView/setIsComprehensiveView：综合/精简 Wiki 类型
  - provider/setProvider、model/setModel、isCustomModel/setIsCustomModel、customModel/setCustomModel：模型选择
  - selectedPlatform/setSelectedPlatform、accessToken/setAccessToken：平台令牌
  - excludedDirs/excludedFiles/includedDirs/includedFiles 及 setter：文件过滤
  - onSubmit/isSubmitting：提交生成 Wiki
  - authRequired/authCode/setAuthCode/isAuthLoading：授权码输入与加载提示
- 样式定制
  - 使用 CSS 变量进行主题适配，如 --card-bg、--border-color、--accent-primary、--foreground、--muted、--background
  - 按钮与输入框聚焦边框使用 accent-primary

```mermaid
flowchart TD
Start(["打开模态"]) --> Repo["显示仓库信息"]
Repo --> Lang["选择 Wiki 语言"]
Lang --> Type{"选择 Wiki 类型"}
Type --> |综合| Model["选择模型/提供者"]
Type --> |精简| Model
Model --> Token["选择平台并输入令牌"]
Token --> Auth{"是否需要授权码?"}
Auth --> |是| Code["输入授权码"]
Auth --> |否| Submit["提交生成 Wiki"]
Code --> Submit
Submit --> End(["关闭模态"])
```

**图示来源**
- [ConfigurationModal.tsx:1-299](file://src/components/ConfigurationModal.tsx#L1-L299)

**章节来源**
- [ConfigurationModal.tsx:1-299](file://src/components/ConfigurationModal.tsx#L1-L299)
- [UserSelector.tsx:1-523](file://src/components/UserSelector.tsx#L1-L523)
- [TokenInput.tsx:1-109](file://src/components/TokenInput.tsx#L1-L109)

### CodeViewer 代码查看器
- 职责
  - 以标签页展示 files 列表，根据 activeFile 拉取内容并缓存
  - 根据 target 高亮 start_line 至 end_line 并平滑滚动到锚点
- 关键属性与事件
  - isOpen、repoUrl、repoType、token、files、target、onSelectFile
  - 自动滚动到 data-highlight-anchor 的行元素
- 样式定制
  - 头部标签高亮、面包屑路径、行号与高亮背景色

```mermaid
flowchart TD
Open(["打开查看器"]) --> Active["确定 activeFile"]
Active --> Fetch{"是否已缓存?"}
Fetch --> |否| Load["请求文件内容"]
Fetch --> |是| Render["渲染代码"]
Load --> Render
Render --> Highlight["高亮目标行范围"]
Highlight --> Scroll["滚动到锚点"]
Scroll --> End(["结束"])
```

**图示来源**
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)

**章节来源**
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)

### Markdown 渲染器
- 职责
  - 渲染 GFM、数学公式、原始 HTML、KaTeX 公式、代码块（含复制按钮）、Mermaid 图表
- 关键属性与事件
  - content：Markdown 字符串
  - 代码块复制按钮触发 navigator.clipboard.writeText
- 样式定制
  - 段落、标题、列表、链接、引用、表格、代码块、内联代码均提供 Tailwind 类；深色模式通过 dark: 前缀适配

```mermaid
flowchart TD
Input["接收 Markdown 内容"] --> Parse["解析为 React 组件树"]
Parse --> CodeBlock{"是否为代码块?"}
CodeBlock --> |是| Syntax["SyntaxHighlighter 高亮"]
CodeBlock --> |否| Normal["普通渲染"]
Parse --> MermaidBlock{"是否为 mermaid 代码块?"}
MermaidBlock --> |是| RenderMM["渲染 Mermaid 组件"]
MermaidBlock --> |否| Continue["继续渲染"]
Syntax --> Output["输出 HTML"]
Normal --> Output
RenderMM --> Output
Continue --> Output
```

**图示来源**
- [Markdown.tsx:1-212](file://src/components/Markdown.tsx#L1-L212)

**章节来源**
- [Markdown.tsx:1-212](file://src/components/Markdown.tsx#L1-L212)

### Mermaid 图表组件
- 职责
  - 初始化 mermaid 配置，渲染 SVG，支持全屏预览与缩放，暗色主题注入 data-theme="dark"
- 关键属性与事件
  - chart、className、zoomingEnabled
  - 全屏模式：ESC 关闭、点击外部区域关闭、缩放按钮
- 样式定制
  - themeCSS 定义节点、边、文本、序列图样式，并提供暗色覆盖

```mermaid
flowchart TD
Init["初始化 mermaid 配置"] --> Render["渲染图表 SVG"]
Render --> Zoom{"是否启用缩放?"}
Zoom --> |是| PanZoom["动态导入 svg-pan-zoom 并绑定"]
Zoom --> |否| Click["点击进入全屏"]
PanZoom --> View["查看/缩放"]
Click --> Fullscreen["全屏预览"]
Fullscreen --> Controls["缩放/重置/关闭"]
View --> End(["结束"])
Controls --> End
```

**图示来源**
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)

**章节来源**
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)

### Ask 对话组件
- 职责
  - 统一对话入口，支持 Fast、Deep Research、Codemap 三种模式
  - 维护 conversationHistory、conversationTurns、researchStages、currentStageIndex
  - 与后端 WebSocket 通信，失败时回退 HTTP 流式响应
  - 在 Codemap 模式下联动 CodeViewer 打开引用文件与行范围
- 关键属性与事件
  - repoInfo、provider/model/isCustomModel/customModel/language
  - onRef：暴露 clearConversation
  - onOpenCodeViewer/onCloseCodeViewer：控制右侧代码查看器
  - 事件：提交问题、切换模式、继续深度研究、阶段导航、下载响应、点击引用跳转
- 状态管理
  - 使用 useState/useRef 管理本地状态与 DOM 引用
  - 通过 useEffect 监听 response/conversationTurns 自动滚动到底部
  - 通过 WebSocket 回调更新 response、researchStages、codemapData 等

```mermaid
sequenceDiagram
participant U as "用户"
participant A as "Ask 组件"
participant W as "websocketClient"
participant S as "后端服务"
participant V as "CodeViewer 组件"
U->>A : 提交问题
A->>A : 判断模式(Fast/Deep/Codemap)
alt Codemap
A->>W : createCodemapWebSocket(request)
W->>S : 发送 NDJSON 请求
S-->>W : phase/codemap/error/done
W-->>A : onEvent(evt)
A->>V : onOpenCodeViewer(target, files)
else Fast/Deep
A->>W : createChatWebSocket(request)
W->>S : 发送 JSON 请求
S-->>W : 流式消息
W-->>A : onMessage(msg)
A->>A : 更新 response/researchStages
end
A->>A : 渲染 Markdown(含 Mermaid)
```

**图示来源**
- [Ask.tsx:1-800](file://src/components/Ask.tsx#L1-L800)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)

**章节来源**
- [Ask.tsx:1-800](file://src/components/Ask.tsx#L1-L800)
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)

### UserSelector 模型选择器
- 职责
  - 从 /api/models/config 获取 providers 与 models，支持自定义模型开关与高级选项（包含/排除目录与文件）
- 关键属性与事件
  - provider/setProvider、model/setModel、isCustomModel/setIsCustomModel、customModel/setCustomModel
  - showFileFilters、excludedDirs/excludedFiles/includedDirs/includedFiles 及 setter
  - 事件：切换 provider、切换模型、切换自定义模型、展开/收起高级选项、切换过滤模式、查看默认值

**章节来源**
- [UserSelector.tsx:1-523](file://src/components/UserSelector.tsx#L1-L523)

### TokenInput 令牌输入
- 职责
  - 选择平台（GitHub/GitLab/Bitbucket）并输入访问令牌，支持折叠/展开与平台切换限制
- 关键属性与事件
  - selectedPlatform/setSelectedPlatform、accessToken/setAccessToken、showTokenSection、onToggleTokenSection、allowPlatformChange

**章节来源**
- [TokenInput.tsx:1-109](file://src/components/TokenInput.tsx#L1-L109)

### LanguageContext 国际化上下文
- 职责
  - 检测浏览器语言、读取 localStorage、动态加载 messages、暴露 language/messages/supportedLanguages/setLanguage
- 关键 API
  - useLanguage()：在组件中获取 messages 与 setLanguage

**章节来源**
- [LanguageContext.tsx:1-210](file://src/contexts/LanguageContext.tsx#L1-L210)
- [i18n.ts:1-15](file://src/i18n.ts#L1-L15)

## 依赖关系分析
- 组件耦合
  - ConfigurationModal 依赖 UserSelector 与 TokenInput，并通过 props 传递语言、模型、令牌、文件过滤等状态
  - Ask 依赖 Markdown、Mermaid、websocketClient，并在 Codemap 模式下通过 onOpenCodeViewer 与 CodeViewer 联动
  - Markdown 依赖 Mermaid 与 react-syntax-highlighter
  - LanguageContext 被 ConfigurationModal、Ask 等组件消费
- 外部依赖
  - react-markdown、remark-gfm、remark-math、rehype-raw、rehype-katex、react-syntax-highlighter、mermaid、svg-pan-zoom（动态导入）
- 潜在循环依赖
  - 无直接循环依赖；Ask 与 CodeViewer 通过父级回调解耦

```mermaid
graph LR
CM["ConfigurationModal"] --> US["UserSelector"]
CM --> TI["TokenInput"]
ASK["Ask"] --> MD["Markdown"]
ASK --> WS["websocketClient"]
MD --> MM["Mermaid"]
ASK --> CV["CodeViewer"]
LC["LanguageContext"] --> CM
LC --> ASK
```

**图示来源**
- [ConfigurationModal.tsx:1-299](file://src/components/ConfigurationModal.tsx#L1-L299)
- [Ask.tsx:1-800](file://src/components/Ask.tsx#L1-L800)
- [Markdown.tsx:1-212](file://src/components/Markdown.tsx#L1-L212)
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)
- [LanguageContext.tsx:1-210](file://src/contexts/LanguageContext.tsx#L1-L210)

**章节来源**
- [ConfigurationModal.tsx:1-299](file://src/components/ConfigurationModal.tsx#L1-L299)
- [Ask.tsx:1-800](file://src/components/Ask.tsx#L1-L800)
- [Markdown.tsx:1-212](file://src/components/Markdown.tsx#L1-L212)
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)
- [CodeViewer.tsx:1-148](file://src/components/CodeViewer.tsx#L1-L148)
- [LanguageContext.tsx:1-210](file://src/contexts/LanguageContext.tsx#L1-L210)

## 性能与优化建议
- 懒加载与按需引入
  - Mermaid 的 svg-pan-zoom 使用动态 import，避免首屏体积过大
  - Markdown 的代码块仅对匹配的语言进行高亮渲染
- 缓存策略
  - CodeViewer 按文件缓存内容，避免重复请求
  - LanguageContext 将语言选择持久化到 localStorage，减少重复检测
- 流式渲染
  - Ask 使用 WebSocket 流式更新 response，提升交互体验；WebSocket 失败时回退 HTTP 流式响应
- 主题与样式
  - 使用 CSS 变量与 Tailwind 的 dark: 前缀，确保明暗主题一致性与可维护性
- 大型图表
  - Mermaid 提供全屏与缩放能力，避免在小容器中渲染复杂图表导致卡顿

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
- WebSocket 连接失败
  - 现象：聊天或 Codemap 无法建立连接
  - 排查：检查 getWsBase 与 getApiBaseUrl 的 host/port 配置；确认 NEXT_PUBLIC_WS_BASE_URL 或 NEXT_PUBLIC_API_PORT 环境变量；后端服务是否运行在预期端口
  - 参考实现：websocketClient.ts 中的 URL 构建与错误回调
- 模型配置加载失败
  - 现象：UserSelector 无法获取 providers/models
  - 排查：检查 /api/models/config 接口可用性；网络与跨域设置；错误提示由组件内部捕获并降级
- 授权码输入无效
  - 现象：ConfigurationModal 中授权码输入后仍提示需要认证
  - 排查：确认 isAuthLoading 状态与后端认证流程；检查 authRequired 与 authCode 是否正确传递
- 图表渲染错误
  - 现象：Mermaid 显示“图表渲染错误”
  - 排查：检查 chart 字符串语法；查看控制台错误信息；确认 themeCSS 与 data-theme 注入逻辑

**章节来源**
- [websocketClient.ts:1-217](file://src/utils/websocketClient.ts#L1-L217)
- [UserSelector.tsx:1-523](file://src/components/UserSelector.tsx#L1-L523)
- [ConfigurationModal.tsx:1-299](file://src/components/ConfigurationModal.tsx#L1-L299)
- [Mermaid.tsx:1-492](file://src/components/Mermaid.tsx#L1-L492)

## 结论
DeepWiki-Open 的核心 UI 组件围绕配置、渲染、对话与可视化展开，采用清晰的组件拆分与上下文共享机制。通过 WebSocket 流式通信、Markdown 与 Mermaid 的深度集成、以及灵活的样式与国际化支持，提供了良好的用户体验与可扩展性。建议在集成时遵循本文的属性与事件约定，结合性能优化与故障排查指南，确保稳定与高效。

[本节为总结，不直接分析具体文件]