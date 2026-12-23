---
kind: error_handling
name: 错误处理：FastAPI HTTPException + Pydantic 校验 + 自定义业务异常 + Next.js 代理转发
category: error_handling
scope:
    - '**'
source_files:
    - api/main.py
    - api/logger.py
    - api/services/research.py
    - api/routers/chat.py
    - api/schemas/base.py
    - src/app/api/auth/status/route.ts
    - src/app/api/wiki/projects/route.ts
    - src/components/CodeViewer.tsx
---

## 1. 整体方案

仓库采用「前后端分离、统一通过 Next.js API Routes 转发」的架构，错误处理分为三层：

- **后端（FastAPI / Python）**：使用 `fastapi.HTTPException` 作为统一的 HTTP 错误载体；业务层抛出自定义异常（如 `RepoNotIndexedError`）；请求体校验由 Pydantic 自动完成并返回 422。
- **前端（Next.js App Router）**：所有 `/src/app/api/*` 路由作为中间层，将请求转发到 Python 后端，并把后端的错误原样或包装后返回给浏览器；网络/解析失败时返回固定结构 `{ error: string }`。
- **日志**：后端统一通过 `api/logger.py` 提供的 `get_logger()` 写入 `logs/application.log`（默认），格式为 `asctime - levelname - name - filename:lineno - message`。

没有全局异常处理器（`@app.exception_handler`）、没有 `try/except` 包裹整个应用、也没有 `panic/recover` 之类的语言级恢复机制——错误以异常形式向上传播到 FastAPI 框架层。

## 2. 关键文件与包

| 文件 | 作用 |
|---|---|
| `api/main.py` | FastAPI 应用入口，注册 CORS 中间件、包含各 router，无全局异常处理 |
| `api/logger.py` | 提供 `get_logger(name)` 与 `setup_logging()`，默认输出到 `logs/application.log`，支持 `LOG_FILE_PATH` / `LOG_MAX_SIZE` / `LOG_BACKUP_COUNT` 环境变量覆盖 |
| `api/services/research.py` | 定义业务异常 `class RepoNotIndexedError(ValueError)` |
| `api/routers/chat.py` | WebSocket 与 SSE 流式聊天路由，集中捕获 `RepoNotIndexedError`、`ValueError` 等并转为 `HTTPException` 或 WS 文本消息 |
| `api/schemas/base.py` | 基于 Pydantic 的请求模型，字段校验失败自动返回 422 |
| `src/app/api/auth/status/route.ts` | 示例：转发后端响应，非 `ok` 时返回 `{ error, status }` |
| `src/app/api/wiki/projects/route.ts` | 示例：对后端 JSON 做 try/catch 解析，失败回退到 `statusText`，网络异常返回 503 |
| `src/components/CodeViewer.tsx` | 前端组件内 `fetch` 失败时设置本地 `error` state |

## 3. 架构与约定

### 3.1 后端异常分类

- **参数校验错误**：由 Pydantic 在 schema 层拦截，返回标准 422 响应体（含 `detail`），无需手动 `raise`。
- **业务语义错误**：定义在 `api/services/` 下的自定义异常类，继承自内置异常（如 `RepoNotIndexedError(ValueError)`）。在 router 层被捕获并映射为带语义化 `detail` 的 `HTTPException`。
- **外部调用/运行时错误**：`ValueError`、`RuntimeError`、通用 `Exception` 在 router 层被 `except Exception as e` 兜底，统一包装成 `HTTPException(status_code=500, detail=...)`。
- **WebSocket 场景**：`handle_websocket_chat` 中不抛 `HTTPException`，而是通过 `_send_if_connect` 发送纯文本错误消息，最后 `finally` 中关闭连接。

### 3.2 HTTP 状态码约定

| 场景 | 状态码 | 来源 |
|---|---|---|
| 缺少 messages / 最后一条不是 user | 400 | `api/routers/chat.py` |
| 仓库未索引 | 425 | `RepoNotIndexedError` -> `HTTPException(425)` |
| 嵌入文档为空 / 尺寸不一致 / 其他 retriever 错误 | 500 | `ValueError` / `Exception` 分支 |
| 流式响应内部异常 | 500 | `StreamingResponse` 外层 `except` |
| 前端无法连接 Python 后端 | 503 | `src/app/api/wiki/projects/route.ts` GET catch |
| 前端请求体校验失败 | 400 | `isDeleteProjectCachePayload` 守卫 |

### 3.3 错误响应体约定

- **后端**：遵循 FastAPI 默认的 `HTTPException` JSON 结构 `{ "detail": "..." }`。
- **前端代理路由**：统一返回 `{ error: string }`，并在 `console.error` 打印原始 `response.status` 与 `JSON.stringify(errorBody)`。
- **WebSocket**：返回纯字符串，形如 `"Error: ..."`，由客户端直接显示。

### 3.4 日志策略

- 所有模块通过 `logger = get_logger(__name__)` 获取子 logger。
- 默认 handler 是 `StreamHandler(stdout)` + 可选 `RotatingFileHandler`（`maxBytes=10MB`, `backupCount=5`）。
- 可通过 `log_cfg.json` 完全替换配置；否则读取 `LOG_FILE_PATH` / `LOG_MAX_SIZE` / `LOG_BACKUP_COUNT` 环境变量。
- 生产环境（`NODE_ENV != production` 判断在 `main.py` 中用于 dev reload，日志路径仍走默认 `logs/application.log`）。

## 4. 观察到的约定与约束

1. **禁止裸 `raise Exception`**：router 层对 `Exception` 的捕获都显式构造 `HTTPException(status_code=500, detail=...)`，避免泄露堆栈。
2. **业务异常必须继承内置异常**：`RepoNotIndexedError` 继承 `ValueError`，使上层可以用 `except ValueError` 同时捕获它，从而复用同一套错误映射逻辑。
3. **Pydantic 负责输入校验**：`api/schemas/base.py` 中的 `field_validator` 把换行分隔字符串归一化为列表，校验失败一律走 FastAPI 默认 422 流程，不在业务代码里手写 `if not x: raise ValueError`。
4. **前端代理路由必须返回 `{ error }` 结构**：`src/app/api/*/route.ts` 中所有 `catch` 分支都返回 `NextResponse.json({ error: ... }, { status })`，保证前端组件只消费单一形态的错误对象。
5. **WebSocket 错误以文本消息而非异常传播**：`api/routers/chat.py` 的 `handle_websocket_chat` 用 `_send_if_connect` 发送 `"Error: ..."` 字符串，而不是抛异常中断连接。
6. **日志必须通过 `get_logger` 获取**：`api/logger.py` 暴露 `__all__ = ["get_logger", "setup_logging"]`，且 `main.py` 在导入 routers 前调用 `setup_logging()`，确保所有子模块都能拿到已配置的 logger。
7. **后端错误信息需对用户友好**：`chat.py` 中对 `No valid documents with embeddings found`、`All embeddings should be of the same size` 等底层异常做了文案重写，避免把技术细节直接暴露给调用方。
8. **前端 fetch 失败统一降级为 503**：`src/app/api/wiki/projects/route.ts` 的 GET catch 固定返回 503，DELETE catch 返回 500，区分“服务不可达”和“内部错误”。
9. **无全局异常处理器**：`api/main.py` 仅注册了 `CORSMiddleware`，未注册任何 `@app.exception_handler`，因此所有未捕获异常都由 FastAPI 框架默认处理（返回 500 + `{"detail": "..."}`）。
10. **Python 侧不使用 `try/finally` 做资源清理**：仅在 WebSocket 的 `finally` 中关闭连接，其余地方依赖解释器 GC 与上下文管理器。

## 5. 适用范围说明

该模式主要覆盖 `api/`（FastAPI 后端）与 `src/app/api/`（Next.js API Routes）两个目录；`src/components/` 中的组件级错误（如 `CodeViewer.tsx` 的 `setError`）属于 UI 局部状态，未纳入统一错误体系。