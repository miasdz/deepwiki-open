# DeepWiki 实操与问题整理手册（Docker Compose / 本地后端）

本文记录在 Linux（Docker 29 + Compose v5）上启动 DeepWiki 的完整实操步骤，以及实际踩到的每个坑与解决办法。

---

## 1. 方式一：Docker Compose 启动（推荐）

### 1.1 前置条件

- Docker 可用，且已配置能访问 Docker Hub 的网络（本机通过 `dockerd` 代理 `http://127.0.0.1:7897`）。
- 仓库根目录已有 `.env`（`docker-compose.yml` 通过 `env_file: .env` 强制引用，文件不存在会直接报错）：

```dotenv
# Server Configuration
PORT=8001
OPENAI_BASE_URL=https://your-openai-compatible-endpoint/v1
OPENAI_API_KEY=your_real_openai_api_key
# 默认生成模型是 google，按需补充
# GOOGLE_API_KEY=your_real_google_api_key
```

> `.env` 已在 `.gitignore` 中，不会被提交。示例里的 `your_openai_api_key`、`https://custom-api-endpoint.com/v1` 只是占位符，真正调用模型前必须换成有效值。

### 1.2 启动命令

```bash
cd deepwiki-open
docker compose up -d --build      # 构建并后台启动
docker compose ps                 # 查看状态，等待 STATUS 变为 healthy
docker compose logs -f deepwiki   # 跟踪日志
docker compose down               # 停止并移除容器
```

### 1.3 启动后的验证（本机实测结果）

```bash
curl -i http://127.0.0.1:8001/health   # 200 {"status":"healthy","service":"deepwiki-api"}
curl -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8001/docs        # 200
curl -o /dev/null -w '%{http_code}\n' http://127.0.0.1:3000/            # 200
```

容器内同时运行两个进程（见 `Dockerfile` 的 `/app/start.sh`）：
- 后端 FastAPI：容器内 `python -m api.main --port ${PORT:-8001}` → 宿主 `8001`
- 前端 Next.js：`node server.js` → 宿主 `3000`

浏览器访问 `http://localhost:3000`。

### 1.4 日志中的“正常提示”（可忽略）

- `MLflow not available. Install with: pip install mlflow` —— adalflow 的可选依赖警告。
- `google.generativeai has ended` / `google.api_core ... FutureWarning` —— 上游弃用提示。
- 启动脚本还会检查 `OPENAI_API_KEY` / `GOOGLE_API_KEY` 并打印 `Warning: ... are not set.`，只要 `.env` 里配齐了需要的 key，这条可以忽略（它只是静态检查变量名）。

---

## 2. Docker Compose 实操中遇到的问题

### 问题 1：`npm ci` 报 lock 文件与 package.json 不同步

报错摘要：

```
npm error `npm ci` can only install packages when your package.json and package-lock.json ... are in sync.
npm error Missing: @emnapi/core@1.11.3 from lock file
npm error Invalid: lock file's @emnapi/wasi-threads@1.2.1 does not satisfy @emnapi/wasi-threads@1.2.3
npm error Missing: @emnapi/core@1.10.0 from lock file
...
Dockerfile:11 RUN npm ci --legacy-peer-deps  exit code 1
```

**原因**：工作区的 `package-lock.json` 被本地较新的 npm（11.x）执行过 `npm install`，改写了 lock，删掉了 `@emnapi/core`、`@emnapi/runtime`、`@emnapi/wasi-threads` 等条目，而镜像里是 Node 20 自带的 npm 10.8.2，严格校验不通过。注意 `package.json` 本身没有改动。

**排查与验证方法**：

```bash
git status --short                      # 看 package-lock.json 是否被改
git diff package-lock.json | head -80   # 对比被删掉/新增的条目

# 在临时目录验证 HEAD 版 lock 是否能通过 npm ci
T=$(mktemp -d) && cp package.json $T/ && git show HEAD:package-lock.json > $T/package-lock.json
(cd $T && npm ci --dry-run --no-audit --no-fund)
```

**解决**：把 `package-lock.json` 恢复为仓库 HEAD 版本（本机已先备份到 `/tmp/package-lock.json.local-backup`）：

```bash
cp package-lock.json /tmp/package-lock.json.local-backup
git show HEAD:package-lock.json > package-lock.json
```

> 如果确实要升级前端依赖，请在 Node 20 / npm 10 环境下执行 `npm install`，并把 `package.json` 和 `package-lock.json` 一并提交，不要只改 lock 文件。
> `yarn.lock` 同理：本次工作区也有未提交改动，但 Docker 构建只用到 npm，不影响镜像构建。

### 问题 2：拉取 BuildKit 前端镜像超时

报错摘要：

```
#4 resolve image config for docker-image://docker.io/docker/dockerfile:1-labs
#4 ERROR: failed to authorize: DeadlineExceeded: context deadline exceeded
failed to solve: DeadlineExceeded: context deadline exceeded
Dockerfile:1 >>> # syntax=docker/dockerfile:1-labs
```

**原因**：Docker 守护进程走代理 `http://127.0.0.1:7897`（`docker info` 可见 `HTTP Proxy/HTTPS Proxy`）。直连 `registry-1.docker.io` 超时，而这一步需要拉取 `# syntax=docker/dockerfile:1-labs` 指定的官方前端镜像以及 `node:20-alpine3.22`、`python:3.11-slim` 两个基础镜像。

**排查方法**：

```bash
curl -s -m 8 -o /dev/null -w 'direct %{http_code}\n' https://registry-1.docker.io/v2/
curl -s -m 8 -o /dev/null -w 'proxy  %{http_code}\n' -x http://127.0.0.1:7897 https://registry-1.docker.io/v2/
docker info | grep -iE 'proxy|mirror'
```

**解决**：确认本地代理（本例为 `verge-mihomo` 监听 7897）正常后，先单独预拉镜像，再重新构建：

```bash
docker pull docker/dockerfile:1-labs
docker pull node:20-alpine3.22
docker pull python:3.11-slim
docker compose up -d --build
```

### 问题 3：健康检查在启动初期短暂失败

`docker inspect` 的 `State.Health.Log` 里会出现前几次 `curl: (7) Failed to connect to localhost port 8001`。

**原因**：容器启动后要先起 Next.js 再起 FastAPI，后端就绪需要十几秒；`docker-compose.yml` 已设置 `start_period: 30s`，属于正常预热过程。只要最终 `docker compose ps` 显示 `healthy` 即正常。

---

## 3. 方式二：本地手动启动后端（Poetry）

### 3.1 安装依赖与启动

```bash
cd deepwiki-open
python -m pip install poetry==2.0.1 && poetry install -C api

# 在仓库根目录执行，必须带 PYTHONPATH
PYTHONPATH=$(pwd) poetry -C api run python -m api.main
```

### 3.2 两个必踩的坑

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| 直接 `python -m api.main` 报 `ModuleNotFoundError: No module named 'dotenv'` | 依赖装在 Poetry 虚拟环境 `~/.cache/pypoetry/virtualenvs/open-deepwiki-api-*/`，而全局 `python`（本例 pyenv 3.12）没有依赖 | 用 `poetry -C api run ...` 或先激活虚拟环境 |
| `poetry -C api run python -m api.main` 报 `No module named 'api'` | `-C api` 会把工作目录切换到 `api/`，而 `api` 包是相对仓库根目录导入的 | 在仓库根目录加上 `PYTHONPATH=$(pwd)` |

验证：`curl http://localhost:8001/health` 返回 200 即可。接口文档：`http://localhost:8001/docs`。

---

## 4. 依赖源相关问题

### 4.1 pip 私服配置对 Poetry 无效

**现象**：设置了 pip 的 `index-url`，`poetry install` 仍然去 PyPI 拉包/报错。

**原因**：Poetry 不读取 `pip.conf`、`PIP_INDEX_URL`、`trusted-host`，它只认项目里的 `[[tool.poetry.source]]`。排查命令：

```bash
pip config debug                      # 查看 pip 配置文件实际位置与内容
poetry config --list                  # 查看 poetry 全局配置
poetry -C api source show             # 查看项目配置的源（未配置时提示使用 PyPI）
```

**正确配置**（项目级，如 `api/pyproject.toml`）：

```bash
poetry -C api source add mirror https://your-mirror/simple/ --priority=primary
poetry -C api lock
poetry -C api install
```

- 私有源需要认证：`poetry config http-basic.mirror <user> <password/token>`
- 自签证书：`export REQUESTS_CA_BUNDLE=/path/to/ca.crt`（Poetry 没有 `trusted-host` 等价项）
- 注意：`poetry config repositories.<name> <url>` 是发布（`poetry publish`）用的，不是拉包源。

### 4.2 用 uv 同步依赖不可行（当前仓库）

- 根目录只有一份过期的 `uv.lock`，没有 `pyproject.toml`，`uv sync` 报 `No pyproject.toml found`。
- `api/pyproject.toml` 使用 Poetry 原生格式（`[tool.poetry.dependencies]`），uv 不识别；实测 `uv sync --directory api` 会提示缺少 `requires-python` 并默认 `>=3.14`，也读不到任何依赖。
- 结论：当前项目直接用 `poetry install -C api`；若要迁移 uv，需先改成 PEP 621 格式并清理根目录过期 `uv.lock`。

---

## 5. 常用运维命令速查

```bash
# Docker
docker compose up -d --build
docker compose ps
docker compose logs -f deepwiki
docker compose restart deepwiki
docker compose down

# 容器内检查
docker exec deepwiki-open-deepwiki-1 curl -s http://localhost:8001/health

# 本地后端（Poetry）
poetry -C api install
PYTHONPATH=$(pwd) poetry -C api run python -m api.main
```
