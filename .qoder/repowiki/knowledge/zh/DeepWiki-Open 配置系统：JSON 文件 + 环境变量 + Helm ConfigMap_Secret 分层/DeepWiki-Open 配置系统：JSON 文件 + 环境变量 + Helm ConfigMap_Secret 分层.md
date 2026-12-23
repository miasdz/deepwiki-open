---
kind: configuration_system
name: DeepWiki-Open 配置系统：JSON 文件 + 环境变量 + Helm ConfigMap/Secret 分层
category: configuration_system
scope:
    - '**'
source_files:
    - api/config.py
    - api/config/generator.json
    - api/config/embedder.json
    - api/config/repo.json
    - api/config/lang.json
    - api/config/generator.litellm.json
    - api/config/embedder.litellm.json
    - api/logger.py
    - api/chat/_stream.py
    - docker-compose.yml
    - Dockerfile
    - next.config.ts
    - charts/deepwiki-open/values.yaml
    - litellm-config.yml
---

## 1. 总体方案

DeepWiki-Open 采用「**运行时 JSON 配置文件 + 进程环境变量 + 部署层 ConfigMap/Secret**」三层叠加的配置体系，后端（FastAPI）与前端（Next.js）共享同一份容器镜像，通过 `docker-compose.yml`、Helm Chart (`charts/deepwiki-open/values.yaml`) 以及独立的 LiteLLM/Ollama 变体进行编排。

核心入口是 `api/config.py`，它负责加载 `api/config/*.json` 系列文件、解析环境变量占位符、把 provider/embedder/repo/lang 等配置合并进全局 `configs` 字典，并暴露 `get_model_config()`、`get_embedder()`、`iterate_files()` 等访问 API。

## 2. 关键文件与包

- **后端配置核心**
  - `api/config.py`：所有配置加载、env 占位符替换、provider/embedder 选择、文件过滤规则。模块级在导入时即执行 `load_generator_config()` / `load_embedder_config()` / `load_repo_config()` / `load_lang_config()`，并把结果写入全局 `configs`。
  - `api/logger.py`：日志配置，支持从 `log_cfg.json`（当前工作目录）或环境变量 `LOG_FILE_PATH` / `LOG_MAX_SIZE` / `LOG_BACKUP_COUNT` 覆盖默认行为。
  - `api/config/generator.json`：LLM 生成器 provider 清单（google/openai/openrouter/ollama/bedrock/azure/dashscope），含 `default_provider`、`providers.<id>.default_model`、`models.<name>` 参数模板。
  - `api/config/embedder.json`：嵌入模型配置，含 `embedder` / `embedder_ollama` / `embedder_google` / `embedder_bedrock` 四个子段，以及 `retriever`、`text_splitter`。
  - `api/config/repo.json`：`file_filters.excluded_dirs/files`、`code_extensions`、`doc_extensions`、`repository.max_size_mb`。
  - `api/config/lang.json`：`supported_languages` 与 `default` 语言映射。
  - `api/config/generator.litellm.json`、`api/config/embedder.litellm.json`：LiteLLM 变体的覆盖配置。

- **环境变量读取**
  - `api/config.py` 顶部直接 `os.environ.get(...)` 读取：`OPENAI_API_KEY`、`LITELLM_API_KEY`、`GOOGLE_API_KEY`、`OPENROUTER_API_KEY`、`AWS_ACCESS_KEY_ID`、`AWS_SECRET_ACCESS_KEY`、`AWS_SESSION_TOKEN`、`AWS_REGION`、`AWS_ROLE_ARN`、`DEEPWIKI_AUTH_MODE`、`DEEPWIKI_AUTH_CODE`、`DEEPWIKI_EMBEDDER_TYPE`、`DEEPWIKI_CONFIG_DIR`。
  - `api/chat/_stream.py` 中引用这些常量做缺失校验并输出提示。

- **部署与环境注入**
  - `docker-compose.yml`：通过 `env_file: .env` 和 `environment:` 注入 `PORT`、`NODE_ENV`、`SERVER_BASE_URL`、`LOG_LEVEL`、`LOG_FILE_PATH`。
  - `Dockerfile`：`ENV PORT=8001`、`ENV NODE_ENV=production`、`ENV SERVER_BASE_URL=http://localhost:${PORT:-8001}`，并以 `${PORT:-8001}` 启动 Python API 与 Next.js。
  - `next.config.ts`：`process.env.SERVER_BASE_URL || 'http://localhost:8001'` 作为所有 `/api/*` 反向代理的目标地址。
  - `src/app/api/*/route.ts`：统一使用 `TARGET_SERVER_BASE_URL = process.env.SERVER_BASE_URL || 'http://localhost:8001'` 转发到后端。
  - `charts/deepwiki-open/values.yaml`：Kubernetes 配置入口，`secret.existingSecret` / `secret.values` 注入密钥，`config.LOG_LEVEL` 等非敏感项进入 ConfigMap，`env` / `envFrom` 追加额外变量；`probes` 指向 `/health` 与 `/api/auth/status`。
  - `litellm-config.yml`：LiteLLM 的 `model_list` + `general_settings.database_url` + `litellm_settings`，被 docker-compose-litellm 变体挂载。

## 3. 架构与约定

### 3.1 配置文件加载顺序与覆盖

`load_json_config(filename)` 的行为定义了明确的优先级：

1. 若设置了环境变量 `DEEPWIKI_CONFIG_DIR`，则优先查找该目录下的同名文件；
2. 否则回退到内置默认路径 `DEFAULT_CONFIG_DIR = Path(__file__).parent / "config"`；
3. 文件不存在时记录 warning 并返回空 dict `{}`，不会抛错。

因此运维只需在 `DEEPWIKI_CONFIG_DIR` 下放置同名 JSON 即可覆盖任意一个内置配置，未覆盖的文件仍使用 bundled 默认值。

### 3.2 环境变量占位符替换

`replace_env_placeholders(config)` 递归遍历 dict/list/string，用正则 `\$\{([A-Z0-9_]+)\}` 匹配形如 `${ENV_VAR}` 的占位符，并从 `os.environ` 取值替换；找不到时记录 warning 并保留原字符串。这使得 JSON 配置可以安全地引用密钥而不必硬编码。

### 3.3 Provider 与 Embedder 的动态绑定

- `CLIENT_CLASSES` 字典把客户端类名映射到实现类；`load_generator_config()` 会先尝试 `provider_config.client_class`，再回退到 `_DEFAULT_PROVIDER_MAP[provider_id]`，最终把 `model_client` 写回 provider 配置。
- `load_embedder_config()` 对 `embedder` / `embedder_ollama` / `embedder_google` / `embedder_bedrock` 四个 key 做同样的 `client_class → model_client` 解析。
- `get_embedder_type()` / `is_ollama_embedder()` / `is_google_embedder()` / `is_bedrock_embedder()` 根据 `model_client.__name__` 或 `client_class` 字符串判断当前 embedder 类型，由 `DEEPWIKI_EMBEDDER_TYPE`（默认 `openai`）驱动。
- `get_model_config(provider, model)` 组装 `model_client` + `model_kwargs`（Ollama 走 `options` 分支，其他走标准结构）。

### 3.4 文件过滤与索引配置

`repo.json` 中的 `file_filters.excluded_dirs` / `excluded_files` 与 `code_extensions` / `doc_extensions` 被 `iterate_files()` 复用，RAG 索引与 wiki 结构树共用同一套 include/exclude 逻辑（见 `api/config.py` 中注释说明）。`_should_process_file()` 同时支持 inclusion 模式（当传入 `included_dirs` / `included_files` 时）与 exclusion 模式。

### 3.5 日志配置

`setup_logging()` 优先读取当前工作目录下的 `log_cfg.json`；不存在时按 `LOG_FILE_PATH`（默认 `api/logs/application.log`）、`LOG_MAX_SIZE`（默认 10MB）、`LOG_BACKUP_COUNT`（默认 5）构建 `dictConfig`，并通过 `RotatingFileHandler` 输出到文件，同时始终输出到 stdout。

### 3.6 前端与后端的边界

- 前端不直接读后端 JSON，而是通过 Next.js API routes 转发请求到 `SERVER_BASE_URL` 指定的后端；`next.config.ts` 还代理了 `/api/wiki_cache`、`/export/wiki`、`/local_repo/structure`、`/auth/status`、`/auth/validate`、`/lang/config` 等路径。
- 前端自身仅依赖 `SERVER_BASE_URL` 这一个环境变量，其余运行期配置全部来自后端。

## 4. 约定与约束

- **Provider 扩展方式**：新增 LLM provider 需在 `api/config.py` 的 `CLIENT_CLASSES` 与 `_DEFAULT_PROVIDER_MAP` 中注册，并在 `generator.json` 中添加对应 entry（可带 `client_class` 指定实现类）。这是代码层面实际生效的约束（`load_generator_config()` 中 `Unknown provider or client class` 警告与 `get_model_config()` 抛出 `ValueError("Configuration for provider ... not found")`）。
- **Embedder 类型枚举**：`get_embedder_type()` 只识别 `bedrock` / `ollama` / `google` / `openai` 四种，其它值回退为 `openai`（见 `api/config.py` 第 278–292 行）。
- **配置缺失容错**：`load_json_config()` 在文件不存在时返回 `{}` 而非抛异常，`load_lang_config()` 在缺少 `supported_languages` 或 `default` 字段时打印 warning 并使用内置默认值（`api/config.py` 第 322–329 行）。
- **环境变量命名规范**：应用相关变量统一以 `DEEPWIKI_` 前缀（`DEEPWIKI_AUTH_MODE`、`DEEPWIKI_AUTH_CODE`、`DEEPWIKI_EMBEDDER_TYPE`、`DEEPWIKI_CONFIG_DIR`），第三方密钥使用上游 SDK 约定的大写变量名（`OPENAI_API_KEY`、`GOOGLE_API_KEY`、`LITELLM_API_KEY`、`OPENROUTER_API_KEY`、`AWS_*`）。
- **Helm 部署约束**：`values.yaml` 中 `strategy.type` 固定为 `Recreate`，因为数据卷是 `ReadWriteOnce` 且应用维护本地状态（`~/.adalflow`），只能单副本运行；`podSecurityContext.runAsNonRoot: true`、`securityContext.readOnlyRootFilesystem: true`、`capabilities.drop: ALL` 强制非 root 与只读根文件系统。
- **健康探针**：Helm 的 startup/liveness 探测统一调用 `/health`（端口 `api`），readiness 探测调用 `/api/auth/status`（端口 `http`），二者必须同时可用。
- **日志覆盖**：可通过在当前工作目录放置 `log_cfg.json` 完全接管日志配置，或通过 `LOG_FILE_PATH` / `LOG_MAX_SIZE` / `LOG_BACKUP_COUNT` 环境变量覆盖默认行为（`api/logger.py` 第 90–107 行）。
- **LiteLLM 变体**：`litellm-config.yml` 中的 `general_settings.database_url` 注释明确说明其会覆盖 docker-compose 中的设置，用于持久化 Admin UI 添加的模型（`store_model_in_db: true`）。