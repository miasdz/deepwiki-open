---
kind: build_system
name: 构建与制品管理：多阶段 Docker + Poetry/Next.js + Helm + GitHub Actions
category: build_system
scope:
    - '**'
source_files:
    - Dockerfile
    - Dockerfile-ollama-local
    - docker-compose.yml
    - docker-compose-litellm.yml
    - package.json
    - api/pyproject.toml
    - .github/workflows/docker-build-push.yml
    - .github/workflows/helm-chart.yml
    - .github/ct.yaml
    - charts/deepwiki-open/Chart.yaml
    - run.sh
---

## 1. 使用的系统与工具

仓库采用「单一容器打包 Next.js 前端 + FastAPI 后端」的构建策略，核心构建系统由以下组件组成：

- **Docker 多阶段构建**：`Dockerfile`（默认）、`Dockerfile-litellm`、`Dockerfile-ollama-local` 三个镜像变体。
- **Node.js / Next.js**：通过 `package.json` 声明依赖，使用 `npm ci --legacy-peer-deps` 安装，`next build` 产出 standalone 输出。
- **Python / Poetry**：`api/pyproject.toml` + `api/poetry.lock` 锁定后端依赖，Poetry 2.0.1 在独立虚拟环境 `/opt/venv` 中安装。
- **docker-compose**：`docker-compose.yml`（基础版）和 `docker-compose-litellm.yml`（含 LiteLLM + PostgreSQL 编排）。
- **Helm Chart**：`charts/deepwiki-open/` 提供 Kubernetes 部署模板。
- **CI/CD**：`.github/workflows/docker-build-push.yml`（多架构镜像构建推送）与 `.github/workflows/helm-chart.yml`（Chart lint/unittest/install）。

## 2. 关键文件

- `Dockerfile`：主镜像，包含 node_deps → node_builder → py_deps → final 四阶段。
- `Dockerfile-ollama-local`：内置 Ollama 及预拉取 `nomic-embed-text`、`qwen3:1.7b` 模型。
- `Dockerfile-litellm`：LiteLLM 变体（未在本轮读取，但被 `docker-compose-litellm.yml` 引用）。
- `api/pyproject.toml`：后端依赖与 Poetry 配置（`package-mode = false`）。
- `package.json`：Next.js 脚本 `dev/build/start/lint/test`，`packageManager` 锁定 yarn 版本。
- `docker-compose.yml` / `docker-compose-litellm.yml`：本地编排入口。
- `run.sh`：`uv run -m api.main` 本地运行后端。
- `.github/workflows/docker-build-push.yml`：GitHub Actions 构建 linux/amd64 + linux/arm64 并合并 manifest。
- `.github/workflows/helm-chart.yml`：helm chart-testing + helm-unittest + kind 安装测试。
- `.github/ct.yaml`：chart-testing 配置。
- `charts/deepwiki-open/Chart.yaml`：Chart 元信息（version 0.1.0, appVersion latest, kubeVersion >=1.25.0）。

## 3. 架构与约定

### 3.1 多阶段 Docker 构建

`Dockerfile` 定义四个阶段：

1. `node_base`：基于 `node:20-alpine3.22`。
2. `node_deps`：仅 `COPY package.json package-lock.json` 并 `npm ci --legacy-peer-deps`，缓存 node_modules。
3. `node_builder`：复制必要源码执行 `NODE_ENV=production npm run build`，产出 `.next/standalone` 与 `public`。
4. `py_deps`：基于 `python:3.11-slim`，安装 Poetry 2.0.1 并以 `--only main` 安装后端依赖到 `.venv`。
5. Final stage：`python:3.11-slim`，安装 Node 20（通过 deb.nodesource），从 `py_deps` 拷贝 `/opt/venv`，从 `node_builder` 拷贝 `.next/standalone` 与 `public`。

最终镜像暴露端口 `${PORT:-8001}`（API）与 `3000`（Next.js），并通过生成的 `/app/start.sh` 同时启动 `python -m api.main --port ${PORT:-8001}` 与 `node server.js`（`PORT=3000 HOSTNAME=0.0.0.0`），以 `wait -n` 等待任一进程退出后退出。

### 3.2 自定义 CA 证书注入

`Dockerfile` 支持 `ARG CUSTOM_CERT_DIR="certs"`，构建时通过 `--mount=type=bind` 将上下文中的 `.crt/.pem` 复制到 `/usr/local/share/ca-certificates/custom` 并执行 `update-ca-certificates`。

### 3.3 镜像变体

- `Dockerfile-ollama-local`：额外阶段 `ollama_base` 根据 `TARGETARCH`（arm64/amd64）下载对应 Ollama 二进制，并在构建期 `ollama pull nomic-embed-text && ollama pull qwen3:1.7b`。运行时 `start.sh` 先 `ollama serve` 再启动 API 与前端。
- `Dockerfile-litellm`：配合 `docker-compose-litellm.yml`，挂载 `litellm-config.yml` 与 `generator.litellm.json`、`embedder.litellm.json`。

### 3.4 docker-compose 编排

- `docker-compose.yml`：单服务 `deepwiki`，映射端口，挂载 `~/.adalflow` 与 `./api/logs`，设置 `mem_limit: 6g`、`mem_reservation: 2g`，健康检查 `curl http://localhost:${PORT:-8001}/health`。
- `docker-compose-litellm.yml`：新增 `db` (postgres:16) 与 `litellm` 服务，`deepwiki` 依赖 litellm 并挂载 LiteLLM 配置文件。

### 3.5 Helm Chart

`charts/deepwiki-open/` 是 application 类型 Chart，`kubeVersion: ">=1.25.0-0"`，`appVersion: "latest"`。CI 中通过 `ct lint --config .github/ct.yaml --all`、`helm unittest charts/deepwiki-open`、`ct install --config .github/ct.yaml --all`（kind）完成校验。

### 3.6 CI/CD 流水线

- `docker-build-push.yml`：对 `main` push 与 PR 触发；矩阵 `linux/amd64`（ubuntu-latest）+ `linux/arm64`（ubuntu-24.04-arm）；PR 分支不 push；使用 `docker/metadata-action` 生成 semver/sha/ref/latest 标签；`buildx imagetools create` 合并多架构 digest 为 manifest list；GHA cache 按 `scope=${{ github.repository }}-${{ github.ref_name }}-${{ matrix.platform }}` 隔离。
- `helm-chart.yml`：仅在 `charts/**`、`.github/ct.yaml`、`.github/workflows/helm-chart.yml` 变更时触发，使用 `azure/setup-helm@v4` (v3.19.0)、`helm/chart-testing-action@v2.8.0`、`helm/kind-action@v1`。

## 4. 约定与约束

- **Node 版本**：构建与运行均使用 Node 20（`node:20-alpine3.22` 与 deb.nodesource node_20.x）。
- **Python 版本**：`^3.11`，Poetry 固定为 `2.0.1`。
- **Next.js 构建产物**：使用 standalone 模式（`.next/standalone`），运行命令为 `node server.js`。
- **环境变量**：`PORT` 默认 `8001`，`NODE_ENV=production`，`SERVER_BASE_URL=http://localhost:${PORT:-8001}`；`start.sh` 会加载 `.env` 文件。
- **必需密钥**：`OPENAI_API_KEY` 与 `GOOGLE_API_KEY` 缺失时打印警告（非阻断）。
- **依赖锁定**：前端使用 `package-lock.json` + `yarn@1.22.22`（`packageManager` 字段）；后端使用 `poetry.lock`。
- **依赖版本覆盖**：`package.json` 中通过 `overrides` 与 `resolutions` 强制 `sharp`、`postcss`、`dompurify`、`source-map-js`、`nanoid`、`katex` 等版本。
- **内存限制**：docker-compose 中 `mem_limit: 6g`、`mem_reservation: 2g`。
- **健康检查**：统一通过 `http://localhost:${PORT:-8001}/health` 探测。
- **镜像标签策略**：semver (`{{version}}`, `{{major}}.{{minor}}`)、short sha、branch ref、PR ref、`latest`。
- **Helm Chart 版本**：`Chart.yaml` 中 `version: 0.1.0`，`appVersion: "latest"`。
- **构建缓存**：Docker Buildx GHA cache scope 按 `repository-ref-name-platform` 区分。
- **Ollama 架构**：`Dockerfile-ollama-local` 要求 `TARGETARCH` 为 `arm64` 或 `amd64`，否则构建失败。
- **Lint/Test 脚本**：`package.json` 中 `test` 指向 `tests/frontend/*.test.mjs`；pytest 通过 `pytest.ini` 与 `tests/run_tests.py` 组织（见 tests 目录结构）。