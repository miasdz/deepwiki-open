---
kind: dependency_management
name: 多语言依赖管理：Yarn/npm + Poetry/uv 双栈与锁定文件策略
category: dependency_management
scope:
    - '**'
source_files:
    - package.json
    - yarn.lock
    - package-lock.json
    - api/pyproject.toml
    - api/poetry.lock
    - uv.lock
    - .python-version
    - Dockerfile
---

## 1. 使用的系统

仓库是一个混合技术栈项目，同时维护两套独立的依赖管理系统：

- **前端（Next.js）**：使用 **Yarn 1** 作为包管理器（`package.json` 中声明 `"packageManager": "yarn@1.22.22+sha512..."`），并通过 `package-lock.json` 生成 npm 锁文件。Docker 构建阶段实际调用的是 `npm ci --legacy-peer-deps`。
- **后端（FastAPI / Python）**：以 **Poetry** 作为声明式依赖管理工具（`api/pyproject.toml` 的 `[tool.poetry]` 段），同时根目录存在 `uv.lock`，由 **uv** 解析并锁定依赖树。Python 版本通过 `.python-version` 指定为 `3.12`。

## 2. 关键文件

| 文件 | 作用 |
| --- | --- |
| `package.json` | 前端运行时与开发依赖声明、`overrides`/`resolutions` 强制降级 |
| `yarn.lock` | Yarn 生成的前端依赖锁定文件 |
| `package-lock.json` | npm 生成的锁文件（被 Docker 的 `npm ci` 消费） |
| `api/pyproject.toml` | Python 依赖声明、Poetry 配置、build-system 指向 `poetry-core>=2.0.0,<3.0.0` |
| `api/poetry.lock` | Poetry 生成的 Python 依赖锁定文件 |
| `uv.lock` | uv 生成的 Python 依赖锁定文件（含 `requires-python = ">=3.12"` 与按 Python 版本的 resolution-markers） |
| `.python-version` | 指定 Python 版本 `3.12` |
| `Dockerfile` | 前端用 `npm ci --legacy-peer-deps`，后端用 `poetry install --only main` |

## 3. 架构与约定

### 前端依赖
- 生产依赖集中在 `dependencies` 段（next、react、mermaid、next-intl 等），开发依赖在 `devDependencies`（eslint、tailwindcss、typescript 等）。
- 通过 `overrides` 和 `resolutions` 两段同时强制多个传递依赖的版本，用于修复已知漏洞（如 `sharp`、`postcss`、`dompurify`、`source-map-js`、`nanoid`、`katex`、`brace-expansion`）。`resolutions` 中还针对 `minimatch/brace-expansion` 做了多级路径覆盖。
- 脚本 `scripts.dev` 使用 `next dev --turbopack --port 3000`，`scripts.build` 为 `next build`。

### 后端依赖
- `api/pyproject.toml` 中直接依赖包括 fastapi、uvicorn、pydantic、openai、anthropic、ollama、boto3、azure-identity 等；同时显式声明了若干传递依赖的下界（`urllib3 >=2.8.0`、`multidict >=6.9.1,<7`、`pyjwt >=2.15.1`），注释说明是为了让 `cve.now` 仍能在 `poetry.lock` 中匹配到这些包。
- `build-system.requires = ["poetry-core>=2.0.0,<3.0.0"]`，构建后端为 `poetry.core.masonry.api`。
- `uv.lock` 记录了完整的已解析依赖树（含 sdist/wheel URL 与 sha256 hash），并区分 Python 3.12 与 3.13 的 resolution-markers。

### 容器化安装流程
- `Dockerfile` 中 Node 阶段执行 `npm ci --legacy-peer-deps`，Python 阶段先 `pip install poetry==2.0.1`，再执行 `poetry config virtualenvs.create true --local && ... && poetry install --no-interaction --no-ansi --only main`，最后清理缓存。
- 最终镜像将 Python venv 复制到 `/opt/venv`，并预取 tiktoken 编码 `cl100k_base`。

## 4. 约定与约束

- **前端包管理器**：`package.json` 通过 `packageManager` 字段锁定 Yarn 版本为 `yarn@1.22.22`（带 sha512 integrity），但 Docker 构建实际使用 `npm ci`，因此 `package-lock.json` 是构建期真正消费的锁定文件。
- **Python 版本**：`.python-version` 声明 `3.12`；`uv.lock` 要求 `requires-python = ">=3.12"`；`api/pyproject.toml` 声明 `python = "^3.11"`。三者存在不一致，应以 `uv.lock` 的 `requires-python` 为准（≥3.12）。
- **Poetry 与 uv 并存**：`api/pyproject.toml` 使用 Poetry 做声明，而 `uv.lock` 提供完整可复现的锁定结果；Docker 构建只调用 Poetry，未使用 uv。
- **安全加固**：前端通过 `overrides` + `resolutions` 强制降级多个传递依赖；Python 侧通过显式声明 `urllib3`、`multidict`、`pyjwt` 下界来规避 CVE。
- **私有源/代理**：未发现 `~/.config/pypoetry/config.toml`、`PYPI_URL`、`NPM_REGISTRY` 或 `GOPRIVATE` 等私有注册表配置，所有依赖均从官方源（pypi.org、registry.npmjs.org）拉取。
- **无 vendoring**：未见 `vendor/`、`node_modules` 提交（仅 `package-lock.json` 与 `yarn.lock` 提交），依赖通过包管理器在构建时解析安装。