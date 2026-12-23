# DeepWiki 部署与私有化模型接入 —— 问题与解决方案手册

本文汇总本次在 **DeepWiki（api/ FastAPI + src/ Next.js）** 上从本地启动、Docker Compose 构建、镜像迁移到私有化模型接入过程中实际遇到的**全部问题、根因与推荐解决办法**。

> 环境参考：Linux + Docker 29 / Compose v5、Poetry 2.0.1、Python 3.11（容器）/ 3.12（本地 Poetry venv）、adalflow 1.1.3。
> 服务端口：后端 `8001`（`/health`、`/docs`），前端 `3000`。
> 更详细的 Docker Compose 实操步骤见 [DOCKER_COMPOSE_GUIDE.zh.md](./DOCKER_COMPOSE_GUIDE.zh.md)。

---

## 0. 问题速查总表

| # | 现象 / 报错 | 一句话根因 | 详见 |
|---|---|---|---|
| 1 | `ModuleNotFoundError: No module named 'dotenv'` | 用了全局 python，依赖装在 Poetry 虚拟环境里 | §1.1 |
| 2 | `ModuleNotFoundError: No module named 'api'` | `poetry -C api` 把工作目录切到了 `api/` | §1.1 |
| 3 | `uv sync` 报错 / 不安装依赖 | 项目是 Poetry 原生格式，根目录只有过期 `uv.lock` | §1.2 |
| 4 | 配了 pip 私服，`poetry install` 仍走 PyPI / 报错 | Poetry 不读 `pip.conf` 和 `PIP_INDEX_URL` | §1.3 |
| 5 | 构建镜像时 `npm ci` 报 `can only install packages when... in sync` | 工作区 `package-lock.json` 被新版 npm 改写，与 npm 10 不兼容 | §2.1 |
| 6 | 构建时报 `docker-image://docker/dockerfile:1-labs ... DeadlineExceeded` | 直连 Docker Hub 超时，未走代理 / 未预拉镜像 | §2.2 |
| 7 | 健康检查初期日志 `curl: (7) Failed to connect to localhost port 8001` | 容器启动预热期，属正常 | §2.3 |
| 8 | 换机器运行镜像后，想改运行时 `.env` 不生效 | `env_file` 只在创建容器时注入；容器内 `/app/.env` 还会覆盖 `-e` | §2.4 |
| 9 | embedding 报 `maximum context length is 8192 tokens. However, you requested 8193 input tokens` | 默认 `split_by: "word"` 按空格切分，无法保证单块 token 上限 | §3.1 |
| 10 | 改了 `OPENAI_BASE_URL`，embedding / 对话还是连别处 | adalflow 1.1.3 的 `OpenAIClient` 不读 `OPENAI_BASE_URL` | §3.1 / §3.3 |
| 11 | 对话报 `Error with openai API: Connection error.` | `provider=openai` 固定连 `https://api.openai.com/v1` | §3.3 |
| 12 | 日志 `No context available from RAG` | INFO 提示，不是报错 | §3.4 |
| 13 | `.env` 里 `LOG_LEVEL=DEBUG` 不生效 | `api/logger.py` 把日志级别硬编码为 `INFO` | §4.1 |
| 14 | 改了 `.env` 后重启容器，环境变量没更新 | `restart` 不会重读 `env_file`，需要 `--force-recreate` | §2.4 |

---

## 1. 本地（Poetry）启动问题

### 1.1 启动后端必踩的两个坑

安装与启动命令（在**仓库根目录**执行）：

```bash
python -m pip install poetry==2.0.1 && poetry install -C api

# 注意：必须带 PYTHONPATH
PYTHONPATH=$(pwd) poetry -C api run python -m api.main
```

| 现象 | 原因 | 解决 |
|---|---|---|
| 直接 `python -m api.main` 报 `No module named 'dotenv'` | 依赖安装在 Poetry 管理的虚拟环境（`~/.cache/pypoetry/virtualenvs/open-deepwiki-api-*/`），全局 `python` 没有依赖 | 用 `poetry -C api run ...`，或先 `poetry -C api shell` / 激活虚拟环境 |
| `poetry -C api run python -m api.main` 报 `No module named 'api'` | `-C api`（`--directory api`）会把工作目录切到 `api/`，而 `api` 包是相对仓库根目录导入的 | 在仓库根目录加 `PYTHONPATH=$(pwd)` |

验证：

```bash
curl http://localhost:8001/health   # {"status":"healthy",...}
```

### 1.2 uv 无法直接同步当前项目的依赖

- 根目录只有一份过期的 `uv.lock`，没有 `pyproject.toml`，`uv sync` 直接报 `No pyproject.toml found`。
- `api/pyproject.toml` 用的是 Poetry 原生格式（`[tool.poetry.dependencies]` 等），uv 只识别 PEP 621（`[project].dependencies`），实测 `uv sync --directory api` 提示缺少 `requires-python` 并默认 `>=3.14`，依赖也读不到。
- 结论：当前直接用 `poetry install -C api`。如果一定要迁 uv，需先把 `api/pyproject.toml` 改成 PEP 621 格式，并清理根目录的旧 `uv.lock`。

### 1.3 pip 私服配置对 Poetry 无效

**现象**：设置 pip 的 `index-url` 后，`poetry install` 仍去 PyPI 拉包／报错。

**原因**：Poetry 完全不读 `pip.conf`、`PIP_INDEX_URL`、`trusted-host`，它只认 Poetry 自己的 source 配置。

排查：

```bash
pip config debug                 # 看 pip 配置到底在哪、内容是什么
poetry config --list
poetry -C api source show        # 查看项目已配置的源
```

配置项目级私有源：

```bash
poetry -C api source add mirror https://your-mirror/simple/ --priority=primary
poetry config http-basic.mirror <user> <password-or-token>   # 需要认证时
poetry -C api lock
poetry -C api install
```

补充：

- 自签证书：`export REQUESTS_CA_BUNDLE=/path/to/ca.crt`（Poetry 没有 `trusted-host` 等价配置）。
- `poetry config repositories.<name> <url>` 是 `poetry publish` 用的发布地址，**不是**拉包源。

---

## 2. Docker Compose 与镜像迁移

### 2.1 构建时 `npm ci` 报 lock 文件不同步

报错摘要：

```
npm error `npm ci` can only install packages when your package.json and package-lock.json ... are in sync.
npm error Missing: @emnapi/core@1.11.3 from lock file
npm error Invalid: lock file's @emnapi/wasi-threads@1.2.1 does not satisfy @emnapi/wasi-threads@1.2.3
```

**原因**：本地工作区的 `package-lock.json` 被较新的 npm（11.x）改写过，缺少 `@emnapi/*` 等条目；镜像里 Node 20 自带的 npm 10.8.2 严格校验不通过。`package.json` 本身没有改动。

**排查**：

```bash
git status --short
git diff package-lock.json | head -80

# 用临时目录验证 HEAD 版 lock 能否通过
T=$(mktemp -d) && cp package.json "$T/" && git show HEAD:package-lock.json > "$T/package-lock.json"
(cd "$T" && npm ci --dry-run --no-audit --no-fund)
```

**解决**：恢复为仓库 HEAD 版本（先备份）：

```bash
cp package-lock.json /tmp/package-lock.json.local-backup
git show HEAD:package-lock.json > package-lock.json
```

> 如果确实要升级前端依赖，请在 Node 20 / npm 10 环境下执行 `npm install`，并同时提交 `package.json` 和 `package-lock.json`，不要只改 lock 文件。

### 2.2 BuildKit 前端镜像拉取超时

报错摘要：

```
#4 resolve image config for docker-image://docker.io/docker/dockerfile:1-labs
#4 ERROR: failed to authorize: DeadlineExceeded: context deadline exceeded
```

**原因**：`Dockerfile` 第 1 行 `# syntax=docker/dockerfile:1-labs` 需要拉取 Docker Hub 的 BuildKit 前端镜像，加上 `node:20-alpine3.22`、`python:3.11-slim` 两个基础镜像。直连 Docker Hub 被墙/超时。

**排查**：

```bash
docker info | grep -iE 'proxy|mirror'
curl -s -m 8 -o /dev/null -w 'direct %{http_code}\n' https://registry-1.docker.io/v2/
curl -s -m 8 -o /dev/null -w 'proxy  %{http_code}\n' -x http://127.0.0.1:7897 https://registry-1.docker.io/v2/
```

**解决**：确认 Docker daemon 代理可用后，先单独预拉镜像，再重新构建：

```bash
docker pull docker/dockerfile:1-labs
docker pull node:20-alpine3.22
docker pull python:3.11-slim
docker compose up -d --build
```

### 2.3 健康检查初期短暂失败（正常）

`docker inspect` 的 `Health.Log` 里前几次出现 `curl: (7) Failed to connect to localhost port 8001`。

原因：容器启动后要先起 Next.js 再起 FastAPI，预热需要十几秒；compose 已设置 `start_period: 30s`。只要最终 `docker compose ps` 为 `healthy` 即正常。期间日志中的 `MLflow not available`、`google.generativeai` 弃用警告也可忽略。

### 2.4 镜像迁移 & 运行时修改 `.env`

#### 2.4.1 导出 / 导入镜像（换机器）

```bash
# 导出机器
docker save deepwiki-open-deepwiki:latest | gzip -1 > deepwiki-open-deepwiki.tar.gz
sha256sum deepwiki-open-deepwiki.tar.gz | tee deepwiki-open-deepwiki.tar.gz.sha256

# 目标机器：拷贝 tar.gz、.sha256、docker-compose.yml、.env 四个文件后
sha256sum -c deepwiki-open-deepwiki.tar.gz.sha256
docker load -i deepwiki-open-deepwiki.tar.gz
docker compose up -d          # 不要加 --build，直接用导入的镜像
```

注意事项：
- 镜像是 `linux/amd64`；若目标机是 arm64，需要 `--platform linux/amd64` 或在目标机重新构建。
- 千万别把真实密钥烤进镜像里的 `/app/.env`（`docker save` 出来的包谁都能解出）。当前镜像内 `/app/.env` 是 0 字节空文件，密钥全部靠 `env_file` / `--env-file` 注入。

#### 2.4.2 环境变量生效优先级（重点）

| 场景 | 优先级（高 → 低） | 说明 |
|---|---|---|
| 本地 `python -m api.main` | 进程环境变量（`export`） > `.env` | `api/main.py` 里 `load_dotenv()` 默认 `override=False` |
| Docker Compose | compose `environment:` > `env_file: .env` | 宿主 shell 里的变量只有在 compose 中写成 `${VAR}` 才会被引用 |
| 容器运行时 | **容器内 `/app/.env`（由 `start.sh` 导出） > `docker run -e` / `--env-file` / compose env** | `start.sh` 里 `export $(grep -v "^#" .env | xargs -r)` 会覆盖同名环境变量 |

#### 2.4.3 推荐改法

**方式一（常规）**：改仓库根目录 `.env`，然后**重建容器**（`restart` 不会重读 `env_file`）：

```bash
docker compose up -d --force-recreate
docker exec deepwiki-open-deepwiki-1 printenv OPENAI_BASE_URL OPENAI_API_KEY
```

**方式二（把新 `.env` 挂进容器）**：适合希望保留镜像不动、只替换 `/app/.env` 的场景：

```bash
# docker run
docker run -d --name deepwiki -p 8001:8001 -p 3000:3000 \
  --env-file .env \
  -v /绝对路径/新.env:/app/.env:ro \
  -v ~/.adalflow:/root/.adalflow \
  deepwiki-open-deepwiki:latest
```

或在 `docker-compose.yml` 的 `volumes:` 里加 `- ./新.env:/app/.env:ro`。

注意事项：
- 路径必须是**绝对路径**且文件必须存在（不存在 Docker 会创建一个同名目录）；
- 容器内 `.env` 会被 `grep | xargs | export` 解析，所以**不要有空格、引号、行内 `#` 注释、Windows CRLF**，否则值会被截断或拆坏；
- 文件内容在容器启动时读取，修改后 `docker compose restart` 即可；若用 `vim` 编辑导致 inode 变化，单文件 bind mount 可能失效，改用 `--force-recreate`；
- 若想彻底屏蔽镜像内 `.env`，可挂 `-v /dev/null:/app/.env:ro`，让 `--env-file` / `-e` 正常生效；
- 验证：`docker exec deepwiki-open-deepwiki-1 sh -c 'cat /app/.env; printenv | grep OPENAI'`。

---

## 3. 私有化模型接入（核心问题）

### 3.0 哪些地方会读 `OPENAI_BASE_URL`？（先看这张表）

| 用途 | 代码位置 | `base_url` 来源 | 读 `OPENAI_BASE_URL` 吗 |
|---|---|---|---|
| Embedding（`embedder.json`） | `api/config.py get_embedder()` | `embedder.json` 的 `initialize_kwargs.base_url`（支持 `${ENV}` 占位符替换） | 只有配置里显式写了才生效 |
| 对话 `provider=openai` | `api/chat/_stream.py` `OpenAIChatStreamer` | `OPENAI_BASE_URL` 环境变量（未设置时默认 `https://api.openai.com/v1/`） | **读**（本项目已修复，见 §3.3 方案 B） |
| 对话 `provider=litellm` | `api/clients/litellm.py` | `LITELLM_BASE_URL` 环境变量 | 读，但是走 LiteLLM 网关 |
| 对话 `provider=openrouter` | `api/clients/openrouter.py` | `OPENROUTER_BASE_URL` 环境变量 | 读，请求 `{base_url}/chat/completions` |
| 对话 `provider=dashscope` | `api/clients/dashscope.py` | `DASHSCOPE_BASE_URL` 环境变量 | 读，默认 `https://dashscope.aliyuncs.com/compatible-mode/v1` |

另外 `api/config.py` 只读取 `OPENAI_API_KEY` 等密钥变量，本身不读 `OPENAI_BASE_URL`；embedding 靠 `embedder.json` 的 `initialize_kwargs` 传入，对话 `openai` provider 已改为在 `OpenAIChatStreamer` 中读取（见 §3.3 方案 B）。

### 3.1 embedding 报 token 超限（8193 > 8192）

报错摘要：

```
This model's maximum context length is 8192 tokens. However, you requested 8193 input tokens ...
Batch embedding documents
```

**原因**：项目默认配置 [api/config/embedder.json](./api/config/embedder.json)：

```json
"text_splitter": { "split_by": "word", "chunk_size": 350, "chunk_overlap": 100 }
```

`split_by: "word"` 是按**空格**切分后按 unit 数合并，`chunk_size` 不是 token 数。遇到中文长段落、minified JS/JSON 等没有空格的长文本时，单个 chunk 的 token 数可能远超 8192。adalflow 切分时用 tiktoken cl100k 估算，而私有模型自己的 tokenizer 可能多算 1~2 个 token（比如 8192 被数成 8193），所以必须留安全余量。

**解决（不改代码，改配置即可）**：把 `text_splitter` 改为 token 级切分：

```json
"text_splitter": {
  "split_by": "token",
  "chunk_size": 1000,
  "chunk_overlap": 200
}
```

- 只有 `split_by: "token"` 时 `chunk_size` 才是 token 数（按 tiktoken 计），1000 远低于 8192 上限，留足模型 tokenizer 差异余量；
- 可选把 `embedder.batch_size` 从 500 降到 100~64，降低整批失败概率、方便定位问题文件；
- **改完必须清掉旧的索引缓存**（`~/.adalflow/databases/*.pkl` 或 `~/.adalflow/repos/*/*/databases/*.pkl`），否则会继续复用旧切分结果，新配置不生效；
- 配置生效位置：改 `api/config/embedder.json`，或用 `DEEPWIKI_CONFIG_DIR` 指向自定义目录放同名 `embedder.json`（该目录里的同名文件会覆盖内置文件，缺的文件继续用内置默认值）。

**`chunk_overlap` 的含义**：相邻分块之间重复保留的内容，`step = chunk_size - chunk_overlap`。例如 `chunk_size=1000, chunk_overlap=200` 时，第 2 块从第 800 个 token 开始，与前一块末尾 200 token 重叠，避免一句话/一个函数被切断丢语义。`chunk_overlap` 必须小于 `chunk_size`，过大会让索引膨胀、检索冗余。

### 3.2 私有化 embedding 的 base_url 正确写法

因为 adalflow 的 `OpenAIClient` 不读 `OPENAI_BASE_URL`，私有 embedding 必须通过 `embedder.json` 的 `initialize_kwargs` 显式传入（仓库示例在 `api/config/embedder.openai_compatible.json.bak`，`${ENV}` 会被 `replace_env_placeholders` 自动替换）：

```json
"embedder": {
  "client_class": "OpenAIClient",
  "initialize_kwargs": {
    "base_url": "${OPENAI_BASE_URL}",
    "api_key": "${OPENAI_API_KEY}"
  },
  "batch_size": 100,
  "model_kwargs": {
    "model": "<你的私有 embedding 模型名>",
    "dimensions": 1024,
    "encoding_format": "float"
  }
}
```

`.env` 里配 `OPENAI_BASE_URL=http://<embedding网关>/v1`、`OPENAI_API_KEY=...`。若日志出现 `Loaded existing database... sample_dims=[1024]`，说明旧库已加载，本次不会重新请求 embedding（其中 `empty` 数量的空向量会被跳过）。

### 3.3 对话报错 `Error with openai API: Connection error.`

**日志特征**：

```
_stream.py:44 - Using openai with model: deepseek-v4
research.py:284 - Error with openai API: Connection error.
  ... httpx/_transports/default.py ...
  ... httpcore/async/connection.py ... connect_tcp
```

**根因（已实测验证）**：

1. 修复前 `OpenAIChatStreamer._build_client()` 是 `return OpenAIClient()`，**没有传 `base_url`**；
2. adalflow 1.1.3 的 `OpenAIClient.__init__` 签名 `base_url: str = "https://api.openai.com/v1/"`，并显式传 `AsyncOpenAI(api_key=..., base_url=self.base_url)`，**全程不读环境变量 `OPENAI_BASE_URL`**；
3. 实测：即使环境里有 `OPENAI_BASE_URL=http://127.0.0.1:18999/v1`，`OpenAIClient()` 的 `base_url` 仍是 `https://api.openai.com/v1/`；
4. 于是对话请求实际去连 `https://api.openai.com`，私有化内网无外网/无路由，TCP 连接失败 → httpx `Connection error.`。

**第二重坑（修好 base_url 后大概率会撞上）**：

- adalflow 1.1.3 的 `OpenAIClient.acall` 处理 LLM 时只走 OpenAI **Responses API**（`client.responses.create`，实际请求 `POST {base_url}/responses`；旧的 `chat.completions.create` 已被注释掉）；
- 而 `api/chat/_stream.py` 的 `_OpenAICompatStreamer.respond_stream` 又是按 chat.completions 的流格式解析的：`chunk.choices[0].delta.content`；
- 结果：① 私有网关若不支持 `/v1/responses` → 404；② 即使支持，返回的事件对象没有 `.choices`，解析会报 `AttributeError`。

**解决方案**：

**方案 A（不改代码，先可用）**：改用支持自定义 base_url 且走 `/chat/completions` 的 provider（`openrouter`）：

```dotenv
OPENROUTER_BASE_URL=http://<私有模型网关IP>:<端口>/v1
OPENROUTER_API_KEY=<你的私有Key>
```

页面/请求里 provider 选 `openrouter`，自定义模型填 `deepseek-v4`。
- `OpenRouterClient` 直接 POST `{base_url}/chat/completions`，兼容标准 OpenAI 接口的网关都能用；
- 它强制 `stream=False` 一次性返回，首字会慢一些，但可用；
- `OPENROUTER_BASE_URL` 末尾不要带 `/`（代码直接拼 `/chat/completions`）。
- `dashscope` provider 同理（`DASHSCOPE_BASE_URL` + `DASHSCOPE_API_KEY`，走 `chat.completions.create`，支持流式）。

**方案 B（推荐长期，已在本仓库落地）**：`api/chat/_stream.py` 已按以下方式修改，`provider=openai` 现在真正读取 `OPENAI_BASE_URL` 并走标准 `/chat/completions`：

1. `OpenAIChatStreamer.use_chat_completions_api = True`，`_build_client` 改为 `OpenAIClient(base_url=os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1/")`；
2. `_OpenAICompatStreamer` 新增 `_create_chat_completion_stream()`：通过 `client.async_client.chat.completions.create(model=..., messages=[{"role":"user","content":prompt}], stream=True, ...)` 调用，按 `chunk.choices[0].delta.content` 解析，不再经过 adalflow 只支持 Responses API 的 `acall`；
3. `provider=litellm` 同样切到该路径（`LiteLLMChatStreamer.use_chat_completions_api = True`）；`azure` 保持不变（其 adalflow client 本来就走 `chat.completions`）。

验证（本地 mock SSE 服务器，`OPENAI_BASE_URL=http://127.0.0.1:18998/v1`）：请求为 `POST /v1/chat/completions`，body `{"messages":[{"role":"user","content":"hi"}],"model":"deepseek-v4","stream":true,"temperature":0.7,"top_p":0.8}`，流式解析得到 `['Hello', ' world']`；`OPENAI_BASE_URL` 末尾带不带 `/` 均可；`tests/unit/test_chat.py` 21 项全部通过。

> 改了 `_stream.py` 后需要重启服务生效：本地重启用 `PYTHONPATH=$(pwd) poetry -C api run python -m api.main`；容器部署时代码是烤进镜像的，需要重新构建镜像 `docker compose up -d --build`（仅 `--force-recreate` 不会应用新代码）。

**方案 C**：部署仓库自带的 LiteLLM 网关（`docker-compose-litellm.yml`），使用 `litellm` provider（`LITELLM_BASE_URL`、`LITELLM_API_KEY`）。

**动手前先探通网关**（在运行容器或私有化机器上执行）：

```bash
# 1) 服务是否可达
curl -sS -m 8 http://<网关IP>:<端口>/v1/models -H "Authorization: Bearer $OPENAI_API_KEY" | head -c 500

# 2) 是否支持 chat/completions（200 即通）
curl -sS -m 10 -o /dev/null -w "%{http_code}\n" \
  http://<网关IP>:<端口>/v1/chat/completions \
  -H "Authorization: Bearer $OPENAI_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"deepseek-v4","messages":[{"role":"user","content":"ping"}]}'

# 3) 是否支持 responses（adalflow 默认调这个，多数私有网关 404）
curl -sS -m 10 -o /dev/null -w "%{http_code}\n" \
  http://<网关IP>:<端口>/v1/responses \
  -H "Authorization: Bearer $OPENAI_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"deepseek-v4","input":"ping"}'
```

排查时注意区分日志里两类地址：`Retriever prepared for http://...git` 是 **Git 仓库地址**（clone 用），不是模型地址；模型地址只由上面 3.0 表里的 `base_url` 决定。

### 3.4 `No context available from RAG` 不是报错

日志 `deepwiki.chat - _prompts.py:24 - No context available from RAG` 是 INFO 级别：本次请求的 RAG context 为空，提示词里加了一句 "Answering without retrieval augmentation"（不带检索增强）。它不会中断对话，不是 `Connection error` 的原因。如果希望 RAG 有内容，检查：仓库是否已完成 Wiki/索引准备（embedding 是否成功写入 `~/.adalflow/databases/*.pkl`）、DB 里是否有有效向量（日志 `Loaded ... documents ... non-empty` 数量）、以及本次检索 query 是否命中文档。

---

## 4. 日志调试

### 4.1 把运行日志改成 DEBUG

**现状**：`api/logger.py` 的 `_default_log_config` 里 handler 和 `deepwiki` logger 的级别都硬编码为 `"INFO"`，所以 `.env` 里写 `LOG_LEVEL=DEBUG` 目前**不生效**。

**方案 A（不改代码）**：在**当前工作目录**放 `log_cfg.json`，`setup_logging()` 会优先加载它整体替换默认配置：

```json
{
  "version": 1,
  "disable_existing_loggers": false,
  "formatters": {
    "default": {
      "format": "%(asctime)s - %(levelname)s - %(name)s - %(filename)s:%(lineno)d - %(message)s"
    }
  },
  "handlers": {
    "stdout": {
      "class": "logging.StreamHandler",
      "level": "DEBUG",
      "formatter": "default",
      "stream": "ext://sys.stdout"
    }
  },
  "loggers": {
    "deepwiki": { "handlers": ["stdout"], "level": "DEBUG", "propagate": false }
  }
}
```

- 本地启动：放在仓库根目录即可（`os.getcwd()` 是仓库根目录；Poetry 的 `-C api` 会切到 `api/`，注意实际 cwd）；
- 容器：挂载到容器工作目录 `-v $(pwd)/log_cfg.json:/app/log_cfg.json:ro`，重建/重启容器生效；
- uvicorn 访问日志（`uvicorn.access`）不受这份配置控制，是独立 logger。

**方案 B（推荐，改代码）**：修改 `api/logger.py` 的 `_default_log_config`，从环境变量读取级别：

```python
level = os.getenv("LOG_LEVEL", "INFO").upper()
handlers["stdout"]["level"] = level
# handlers["ps_file"]["level"] = level
loggers["deepwiki"]["level"] = level
```

改完后 `.env` 里 `LOG_LEVEL=DEBUG` 生效，重建容器即可。

---

## 5. 常用排查命令速查

```bash
# 服务健康
curl -s http://127.0.0.1:8001/health
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8001/docs
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:3000/

# 容器内实际生效的环境变量
docker exec deepwiki-open-deepwiki-1 sh -c 'printenv | grep -E "OPENAI|OPENROUTER|DASHSCOPE|DEEPWIKI|LOG" | sed -E "s/(KEY=).*/\1<redacted>/"'
docker exec deepwiki-open-deepwiki-1 sh -c 'cat /app/.env'

# 容器能不能连到私有网关
docker exec deepwiki-open-deepwiki-1 sh -c 'curl -sS -m 8 -o /dev/null -w "%{http_code}\n" "$OPENAI_BASE_URL/models" -H "Authorization: Bearer $OPENAI_API_KEY"'

# 改了 .env 后重建
docker compose up -d --force-recreate

# 看应用日志（stdout + 挂载的文件）
docker compose logs -f deepwiki
tail -f api/logs/application.log

# 本地 Poetry
poetry -C api source show
PYTHONPATH=$(pwd) poetry -C api run python -m api.main
```

---

## 6. 相关文档

- [DOCKER_COMPOSE_GUIDE.zh.md](./DOCKER_COMPOSE_GUIDE.zh.md)：Docker Compose / 本地 Poetry 完整实操、lock 文件与镜像拉取问题详细记录
- [README.zh.md](./README.zh.md)：项目中文说明、提供商与配置目录、环境变量说明
- [api/README-zh-CN/translation.md](./api/README-zh-CN/translation.md)：`api/README.md` 中文译文（后端目录结构与模块说明）
