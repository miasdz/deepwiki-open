# Docker容器化部署

<cite>
**本文引用的文件**   
- [Dockerfile](file://Dockerfile)
- [docker-compose.yml](file://docker-compose.yml)
- [docker-compose-litellm.yml](file://docker-compose-litellm.yml)
- [docker-compose-litellm.env](file://docker-compose-litellm.env)
- [.dockerignore](file://.dockerignore)
- [DOCKER_COMPOSE_GUIDE.zh.md](file://DOCKER_COMPOSE_GUIDE.zh.md)
- [TROUBLESHOOTING.zh.md](file://TROUBLESHOOTING.zh.md)
- [api/config.py](file://api/config.py)
</cite>

## 目录

1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考虑](#性能考虑)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介

本文面向希望使用 Docker 和 Docker Compose 部署 DeepWiki 的工程师与运维人员，重点说明以下内容：

- 多阶段构建过程：Node.js 前端依赖安装、Next.js 生产构建、Python 后端依赖安装、最终镜像裁剪。
- 环境变量注入机制：`.env`、Compose `environment`、容器内 `/app/.env` 的优先级与注意事项。
- 自定义证书配置：通过构建参数把 `.crt` / `.pem` 加入系统信任库。
- 端口映射与服务暴露：API 端口与 Next.js 前端端口。
- Docker Compose 编排：服务依赖、网络、数据卷挂载、健康检查、资源限制。
- LiteLLM 集成编排：PostgreSQL、LiteLLM 网关与 DeepWiki 的组合。
- 本地开发环境搭建、生产部署脚本建议、容器监控方案。
- 常见问题排查、性能调优与安全加固建议。

## 项目结构

仓库采用前后端同仓组织：

- 前端基于 Next.js，源码位于 `src/`，构建产物为 `.next/standalone`。
- 后端基于 FastAPI，源码位于 `api/`，依赖由 Poetry 管理。
- 容器化入口是根目录的 `Dockerfile`，编排入口是 `docker-compose.yml`。
- 可选的 LiteLLM 编排入口是 `docker-compose-litellm.yml` 与 `docker-compose-litellm.env`。
- 构建忽略规则在 `.dockerignore`，用于减小构建上下文体积。

```mermaid
graph TB
A["开发者工作区"] --> B["Docker 构建上下文"]
B --> C["Node.js 依赖安装阶段"]
B --> D["Next.js 生产构建阶段"]
B --> E["Python 依赖安装阶段"]
C --> F["最终运行镜像"]
D --> F
E --> F
F --> G["FastAPI 后端进程"]
F --> H["Next.js 前端进程"]
I["docker-compose.yml"] --> F
J["docker-compose-litellm.yml"] --> K["PostgreSQL"]
J --> L["LiteLLM 网关"]
J --> F
```

**图示来源**   
- [Dockerfile:1-118](file://Dockerfile#L1-L118)
- [docker-compose.yml:1-30](file://docker-compose.yml#L1-L30)
- [docker-compose-litellm.yml:1-71](file://docker-compose-litellm.yml#L1-L71)

**章节来源**   
- [Dockerfile:1-118](file://Dockerfile#L1-L118)
- [docker-compose.yml:1-30](file://docker-compose.yml#L1-L30)
- [.dockerignore:1-60](file://.dockerignore#L1-L60)

## 核心组件

### 多阶段 Docker 构建

`Dockerfile` 使用多阶段构建，分为以下关键阶段：

| 阶段 | 基础镜像 | 主要职责 | 输出 |
|---|---|---|---|
| `node_base` | `node:20-alpine3.22` | 提供 Node.js 公共基础 | 被后续阶段复用 |
| `node_deps` | `node_base` | 仅复制 `package.json` 与 `package-lock.json`，执行 `npm ci --legacy-peer-deps` | 缓存 `node_modules` |
| `node_builder` | `node_base` | 复制必要前端源码与配置文件，设置 Node 内存上限，执行 Next.js 生产构建 | `.next/standalone` 与静态资源 |
| `py_deps` | `python:3.11-slim` | 安装 Poetry，创建并安装 Python 主依赖，清理缓存 | `.venv` |
| 最终镜像 | `python:3.11-slim` | 安装 Node.js、导入 Python 虚拟环境、复制前端构建产物、生成启动脚本、暴露端口 | 可运行的单镜像 |

该设计的好处是：

- 前端依赖安装与构建产物分离，避免把完整 `node_modules` 放入最终镜像。
- Python 依赖单独缓存，减少重复安装时间。
- 最终镜像只包含运行时所需内容，体积更小、启动更快。

**章节来源**   
- [Dockerfile:6-24](file://Dockerfile#L6-L24)
- [Dockerfile:25-34](file://Dockerfile#L25-L34)
- [Dockerfile:37-84](file://Dockerfile#L37-L84)

### 环境变量注入机制

环境变量存在多个注入点，理解优先级对排错非常重要：

1. **Compose 层**  
   `docker-compose.yml` 中的 `env_file` 会加载 `.env`；`environment` 可以覆盖同名变量。
2. **容器启动脚本层**  
   镜像内 `/app/start.sh` 会在启动时读取容器内的 `/app/.env`，并通过 shell 导出环境变量。
3. **应用层**  
   后端代码会把部分密钥写入进程环境变量，供下游客户端或 SDK 读取。

需要注意的关键行为：

- 如果容器内存在 `/app/.env`，它可能覆盖 `-e`、`--env-file` 或 Compose `environment` 中同名变量。
- 若希望完全由外部控制环境变量，可以把宿主 `.env` 以只读方式挂载到容器内 `/app/.env`，或者用 `/dev/null` 屏蔽镜像内默认空文件。
- 修改 `.env` 后，Compose 的 `restart` 不会重新读取 `env_file`，需要重建或强制重建容器。

```mermaid
flowchart TD
Start(["容器启动"]) --> CheckEnvFile["检查容器内是否存在 /app/.env"]
CheckEnvFile --> HasEnv{"存在 .env ?"}
HasEnv --> |是| ExportEnv["从 .env 导出环境变量"]
HasEnv --> |否| SkipExport["跳过 .env 导出"]
ExportEnv --> StartBackend["启动 FastAPI 后端"]
SkipExport --> StartBackend
StartBackend --> StartFrontend["启动 Next.js 前端"]
StartFrontend --> WaitProcess["等待任一进程退出"]
```

**图示来源**   
- [Dockerfile:89-106](file://Dockerfile#L89-L106)
- [docker-compose.yml:9-19](file://docker-compose.yml#L9-L19)

**章节来源**   
- [Dockerfile:89-117](file://Dockerfile#L89-L117)
- [docker-compose.yml:9-19](file://docker-compose.yml#L9-L19)
- [api/config.py:39-68](file://api/config.py#L39-L68)
- [TROUBLESHOOTING.zh.md:179-215](file://TROUBLESHOOTING.zh.md#L179-L215)

### 自定义证书配置

`Dockerfile` 支持通过构建参数传入自定义 CA 证书目录：

- 构建参数名为 `CUSTOM_CERT_DIR`，默认值为 `certs`。
- 构建过程中会把指定目录下的 `.crt` 与 `.pem` 复制到系统证书目录，并执行证书更新。
- 如果目录不存在或未指定，则跳过证书安装，不影响构建。

适用场景：

- 企业内网代理或私有模型网关使用自签证书。
- 需要通过系统信任库让 Python、Node.js 等运行时正确验证 HTTPS 连接。

**章节来源**   
- [Dockerfile:3-4](file://Dockerfile#L3-L4)
- [Dockerfile:56-69](file://Dockerfile#L56-L69)

### 端口映射与服务暴露

镜像暴露两个端口：

| 端口 | 用途 | 说明 |
|---|---|---|
| `8001` | FastAPI 后端 | 默认端口可通过 `PORT` 环境变量覆盖 |
| `3000` | Next.js 前端 | 固定作为前端访问入口 |

Compose 默认将 API 端口映射到宿主机 `${PORT:-8001}`，并将前端端口映射到宿主机 `3000`。

**章节来源**   
- [Dockerfile:85-86](file://Dockerfile#L85-L86)
- [Dockerfile:108-111](file://Dockerfile#L108-L111)
- [docker-compose.yml:6-8](file://docker-compose.yml#L6-L8)

## 架构总览

DeepWiki 的单镜像部署模式如下：

- 一个容器同时运行 FastAPI 后端与 Next.js 前端。
- 后端负责 API、RAG、嵌入、任务处理等逻辑。
- 前端负责页面渲染、用户交互与模型选择。
- 数据持久化通过数据卷挂载到宿主机。
- 日志通过数据卷持久化，便于查看与归档。

```mermaid
graph TB
Client["浏览器或调用方"] --> Front["Next.js 前端 :3000"]
Client --> Api["FastAPI 后端 :8001"]
Front --> Api
Api --> Embedding["嵌入与向量索引"]
Api --> Model["外部模型或网关"]
Persist["宿主机数据卷"] --> Embedding
LogVol["宿主机日志目录"] --> Api
```

**图示来源**   
- [Dockerfile:89-106](file://Dockerfile#L89-L106)
- [docker-compose.yml:17-19](file://docker-compose.yml#L17-L19)

## 详细组件分析

### Dockerfile 多阶段构建流程

#### Node.js 依赖安装与构建

- `node_deps` 阶段只安装依赖，不复制源码，便于利用 Docker 层缓存。
- `node_builder` 阶段复制必要的前端源码与配置文件，设置 `NODE_OPTIONS` 提高构建内存上限，关闭遥测，然后执行生产构建。
- 构建完成后，最终镜像只复制 `.next/standalone` 与静态资源，不包含完整 `node_modules`。

#### Python 依赖安装

- `py_deps` 阶段安装 Poetry，启用本地虚拟环境，并只安装主依赖。
- 最终镜像复制 `.venv` 到 `/opt/venv`，并把虚拟环境 bin 目录加入 `PATH`。
- 初始化 tiktoken 编码缓存，避免首次请求时动态下载。

#### 启动脚本与双进程管理

镜像内生成 `/app/start.sh`，负责：

- 读取容器内 `/app/.env` 并导出环境变量。
- 检查是否缺少必要的 API Key，打印警告。
- 后台启动 FastAPI 后端。
- 后台启动 Next.js 前端。
- 使用 `wait -n` 等待任一进程退出，使容器生命周期与业务进程绑定。

```mermaid
flowchart TD
BuildStart["开始构建"] --> NodeDeps["安装 Node.js 依赖"]
NodeDeps --> NodeBuild["构建 Next.js 生产产物"]
NodeBuild --> PyDeps["安装 Python 依赖"]
PyDeps --> FinalStage["组装最终镜像"]
FinalStage --> CopyApi["复制 api 源码"]
CopyApi --> CopyFront["复制前端构建产物"]
CopyFront --> CreateScript["生成 start.sh"]
CreateScript --> ExposePorts["暴露端口"]
ExposePorts --> SetEnv["设置默认环境变量"]
SetEnv --> End(["完成构建"])
```

**图示来源**   
- [Dockerfile:6-24](file://Dockerfile#L6-L24)
- [Dockerfile:25-34](file://Dockerfile#L25-L34)
- [Dockerfile:37-84](file://Dockerfile#L37-L84)
- [Dockerfile:89-117](file://Dockerfile#L89-L117)

**章节来源**   
- [Dockerfile:6-24](file://Dockerfile#L6-L24)
- [Dockerfile:25-34](file://Dockerfile#L25-L34)
- [Dockerfile:37-84](file://Dockerfile#L37-L84)
- [Dockerfile:89-117](file://Dockerfile#L89-L117)

### docker-compose.yml 编排分析

`docker-compose.yml` 定义了一个 `deepwiki` 服务，主要配置包括：

| 配置项 | 作用 |
|---|---|
| `build.context` | 指定构建上下文为仓库根目录 |
| `build.dockerfile` | 指定使用根目录 `Dockerfile` |
| `ports` | 映射 API 端口与前端端口 |
| `env_file` | 强制加载 `.env` |
| `environment` | 覆盖或补充环境变量 |
| `volumes` | 持久化嵌入数据与日志 |
| `mem_limit` | 限制最大内存 |
| `mem_reservation` | 预留最小内存 |
| `healthcheck` | 通过 `/health` 接口检测后端健康状态 |

```mermaid
sequenceDiagram
participant User as "用户"
participant Compose as "Docker Compose"
participant Container as "deepwiki 容器"
participant Backend as "FastAPI 后端"
participant Frontend as "Next.js 前端"
User->>Compose : "docker compose up -d --build"
Compose->>Container : "构建并启动容器"
Container->>Backend : "启动后端服务"
Container->>Frontend : "启动前端服务"
Compose->>Backend : "周期性执行健康检查"
Backend-->>Compose : "返回健康状态"
Compose-->>User : "显示 healthy"
User->>Frontend : "访问 http : //localhost : 3000"
Frontend->>Backend : "调用 API"
Backend-->>Frontend : "返回数据"
```

**图示来源**   
- [docker-compose.yml:1-30](file://docker-compose.yml#L1-L30)
- [Dockerfile:89-106](file://Dockerfile#L89-L106)

**章节来源**   
- [docker-compose.yml:1-30](file://docker-compose.yml#L1-L30)

### docker-compose-litellm.yml 编排分析

`docker-compose-litellm.yml` 提供了带 LiteLLM 网关的完整编排：

| 服务 | 镜像或构建 | 主要用途 |
|---|---|---|
| `db` | `postgres:16` | LiteLLM 元数据存储 |
| `litellm` | `ghcr.io/berriai/litellm:v1.83.10-stable` | OpenAI 兼容网关 |
| `deepwiki` | 构建当前仓库镜像 | 前端与后端 |

关键特性：

- `litellm` 依赖 `db`。
- `deepwiki` 依赖 `litellm`。
- `deepwiki` 使用 `docker-compose-litellm.env` 注入 LiteLLM 相关环境变量。
- `deepwiki` 挂载 LiteLLM 专用的 generator 与 embedder 配置，覆盖内置默认值。
- 数据卷 `deepwiki_litellm_db` 持久化 PostgreSQL 数据。

```mermaid
graph TB
DB["PostgreSQL :5432"] --> LiteLLM["LiteLLM 网关 :4000"]
LiteLLM --> DeepWiki["DeepWiki :8001 / :3000"]
Env["docker-compose-litellm.env"] --> DeepWiki
Config["LiteLLM 专用配置"] --> DeepWiki
```

**图示来源**   
- [docker-compose-litellm.yml:1-71](file://docker-compose-litellm.yml#L1-L71)
- [docker-compose-litellm.env:1-8](file://docker-compose-litellm.env#L1-L8)

**章节来源**   
- [docker-compose-litellm.yml:1-71](file://docker-compose-litellm.yml#L1-L71)
- [docker-compose-litellm.env:1-8](file://docker-compose-litellm.env#L1-L8)

### 环境变量与认证配置

后端在启动时会把若干密钥写入进程环境变量，例如：

- `OPENAI_API_KEY`
- `LITELLM_API_KEY`
- `GOOGLE_API_KEY`
- `OPENROUTER_API_KEY`
- AWS 相关凭证
- Wiki 认证模式与授权码

此外，嵌入器类型、配置目录等也通过环境变量控制。

**章节来源**   
- [api/config.py:39-68](file://api/config.py#L39-L68)

## 依赖关系分析

### 构建期依赖

| 依赖类型 | 管理工具 | 位置 | 说明 |
|---|---|---|---|
| Node.js 前端依赖 | npm | `package.json`、`package-lock.json` | 使用 `npm ci --legacy-peer-deps` 严格安装 |
| Python 后端依赖 | Poetry | `api/pyproject.toml`、`api/poetry.lock` | 使用 Poetry 2.0.1 安装主依赖 |

### 运行期依赖

| 组件 | 运行环境 | 说明 |
|---|---|---|
| FastAPI 后端 | Python 3.11 | 使用虚拟环境 `/opt/venv` |
| Next.js 前端 | Node.js 20 | 使用 `.next/standalone` 独立运行 |
| 外部模型 | HTTP 接口 | 可通过 `OPENAI_BASE_URL`、`LITELLM_BASE_URL` 等指向私有网关 |

```mermaid
graph LR
PackageJson["package.json"] --> Npm["npm ci"]
PoetryLock["poetry.lock"] --> Poetry["poetry install"]
Npm --> Standalone[".next/standalone"]
Poetry --> Venv["/opt/venv"]
Standalone --> Runtime["运行镜像"]
Venv --> Runtime
```

**图示来源**   
- [Dockerfile:8-23](file://Dockerfile#L8-L23)
- [Dockerfile:25-34](file://Dockerfile#L25-L34)
- [Dockerfile:71-83](file://Dockerfile#L71-L83)

**章节来源**   
- [Dockerfile:8-23](file://Dockerfile#L8-L23)
- [Dockerfile:25-34](file://Dockerfile#L25-L34)
- [Dockerfile:71-83](file://Dockerfile#L71-L83)

## 性能考虑

### 构建性能优化

- 使用多阶段构建，避免把完整 `node_modules` 放入最终镜像。
- 先安装依赖再复制源码，充分利用 Docker 层缓存。
- 关闭 Next.js 遥测，减少构建期网络请求。
- 设置 `NODE_OPTIONS` 提高 Node.js 构建内存上限，降低大项目构建失败概率。
- Python 依赖安装后清理 Poetry 缓存，减小中间层体积。

### 运行期性能优化

- 使用 `mem_limit` 与 `mem_reservation` 限制容器内存，防止 OOM 影响宿主机。
- 健康检查间隔较长，适合 AI 类服务冷启动较慢的特点。
- 嵌入数据与日志通过数据卷持久化，避免容器重启导致索引丢失。
- 生产环境建议根据实际 QPS 调整后端 Worker 数、前端并发与模型网关限流策略。

[本节为通用指导，不直接分析具体代码文件]

## 故障排查指南

### 常见构建问题

| 现象 | 可能原因 | 建议处理方式 |
|---|---|---|
| `npm ci` 报 lock 文件不同步 | 本地 `package-lock.json` 被新版 npm 改写 | 恢复为仓库 HEAD 版本，或在 Node 20 环境下重新生成 |
| 拉取 BuildKit 前端镜像超时 | 直连 Docker Hub 超时或代理未生效 | 预拉基础镜像，确认 Docker daemon 代理可用 |
| 健康检查初期失败 | 容器启动预热期，后端尚未就绪 | 等待 `start_period` 后重试，最终 healthy 即正常 |

**章节来源**   
- [DOCKER_COMPOSE_GUIDE.zh.md:59-131](file://DOCKER_COMPOSE_GUIDE.zh.md#L59-L131)
- [TROUBLESHOOTING.zh.md:94-159](file://TROUBLESHOOTING.zh.md#L94-L159)

### 环境变量不生效

- 修改 `.env` 后仅 `restart` 不会重读 `env_file`，应使用 `--force-recreate` 或重建容器。
- 容器内 `/app/.env` 会被启动脚本导出，可能覆盖 `-e` 或 Compose `environment`。
- 若只想用外部 `.env`，可将宿主文件以只读方式挂载到 `/app/.env`，或用 `/dev/null` 屏蔽镜像内默认文件。

**章节来源**   
- [TROUBLESHOOTING.zh.md:179-215](file://TROUBLESHOOTING.zh.md#L179-L215)

### 日志级别与调试

- 当前后端日志级别默认硬编码为 INFO，`.env` 中 `LOG_LEVEL=DEBUG` 不一定生效。
- 可通过挂载 `log_cfg.json` 替换日志配置，或修改后端日志模块从环境变量读取级别。
- 容器内日志可通过 `docker compose logs` 查看，也可查看挂载的 `api/logs/application.log`。

**章节来源**   
- [TROUBLESHOOTING.zh.md:368-411](file://TROUBLESHOOTING.zh.md#L368-L411)

### 私有模型接入问题

- embedding token 超限通常是因为按空格切分导致单个 chunk 过大，应改为 token 级切分并保留安全余量。
- embedding 的 `base_url` 需通过嵌入器配置的 `initialize_kwargs` 显式传入。
- 对话 provider 为 `openai` 时，若私有网关不支持 Responses API，应改用 `openrouter`、`dashscope` 或 LiteLLM provider。
- 排查时应区分 Git 仓库地址与模型网关地址。

**章节来源**   
- [TROUBLESHOOTING.zh.md:232-358](file://TROUBLESHOOTING.zh.md#L232-L358)

## 结论

DeepWiki 的 Docker 部署采用单镜像多进程模式，通过多阶段构建实现前端与后端依赖隔离，通过 Compose 实现服务编排、数据持久化与健康检查。环境变量注入存在多层优先级，自定义证书可在构建期注入系统信任库。对于私有化模型，推荐使用 LiteLLM 网关或明确指定 provider 的 `base_url`。生产部署时应关注镜像体积、内存限制、日志持久化、健康检查与证书安全。

[本节为总结性内容，不直接分析具体代码文件]

## 附录

### 本地开发环境搭建建议

推荐步骤：

1. 安装 Poetry 2.0.1。
2. 在仓库根目录安装后端依赖。
3. 使用 `PYTHONPATH` 指向仓库根目录，启动后端。
4. 通过 `curl` 验证 `/health` 与 `/docs`。
5. 前端可使用 Next.js 开发服务器，或通过 Compose 构建后的镜像访问 `http://localhost:3000`。

**章节来源**   
- [DOCKER_COMPOSE_GUIDE.zh.md:133-153](file://DOCKER_COMPOSE_GUIDE.zh.md#L133-L153)
- [TROUBLESHOOTING.zh.md:32-61](file://TROUBLESHOOTING.zh.md#L32-L61)

### 生产环境部署脚本建议

建议在生产环境中：

- 使用 CI/CD 构建镜像并推送到私有镜像仓库。
- 使用 `docker save` 与 `sha256sum` 校验镜像完整性。
- 目标机器使用 `docker load` 导入镜像，避免每次重新构建。
- 使用 `docker compose up -d` 启动，不要加 `--build`。
- 通过只读挂载方式注入 `.env` 与敏感配置。
- 定期备份 `~/.adalflow` 与 `api/logs`。

**章节来源**   
- [TROUBLESHOOTING.zh.md:160-178](file://TROUBLESHOOTING.zh.md#L160-L178)

### 容器监控方案建议

建议监控以下指标：

- 容器 CPU、内存、磁盘与网络 IO。
- 后端 `/health` 返回状态。
- 前端 `3000` 端口可达性。
- 日志文件大小与增长速率。
- 嵌入索引文件变化。
- 外部模型网关连通性与延迟。

[本节为通用指导，不直接分析具体代码文件]

### 安全加固建议

- 不要把真实密钥写入镜像或提交到版本库。
- 使用只读挂载方式注入 `.env` 与配置文件。
- 最小化暴露端口，仅开放 `3000` 与 `8001`。
- 在企业网络中使用自定义 CA 证书，并在构建期注入系统信任库。
- 限制容器内存，避免 OOM 影响宿主机。
- 定期轮换 API Key 与数据库密码。
- 对日志进行轮转与脱敏，避免泄露敏感信息。

[本节为通用指导，不直接分析具体代码文件]