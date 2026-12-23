---
kind: logging_system
name: Python 后端基于 logging + RotatingFileHandler 的日志系统
category: logging_system
scope:
    - '**'
source_files:
    - api/logger.py
    - api/main.py
    - api/logs/application.log
---

## 1. 使用的框架与工具

后端（`api/`）使用 Python 标准库 `logging`，未引入第三方日志框架（如 loguru、structlog）。日志通过 `logging.config.dictConfig` 以字典配置方式初始化，输出到 stdout 和按大小轮转的文件。

## 2. 核心文件

- `api/logger.py`：日志系统的唯一入口，导出 `get_logger` 与 `setup_logging`。
- `api/main.py`：应用启动时调用 `setup_logging()`，并通过 `get_logger(__name__)` 获取模块级 logger。
- `api/logs/application.log`：默认日志文件路径（由 `LOG_FILE_PATH` 环境变量覆盖）。

## 3. 架构与约定

### 3.1 Logger 命名空间
所有业务代码统一通过 `from api.logger import get_logger` 获取 logger。`get_logger(name)` 以根 logger `deepwiki` 为父节点，再 `getChild(name)` 创建子 logger；若 `name=None` 则直接使用 `deepwiki` 根 logger。因此实际 logger 名称形如 `deepwiki.<module>`（例如 `deepwiki.chat._stream`、`deepwiki.routers.codemap`）。

### 3.2 配置加载优先级
`setup_logging()` 按以下顺序决定配置来源：
1. 若当前工作目录下存在 `log_cfg.json`，则从该 JSON 文件加载完整 `dictConfig` 配置（并自动创建文件 handler 的父目录）。
2. 否则使用内置 `_default_log_config(path, max_bytes, backup_count)` 生成默认配置。

### 3.3 默认处理器（handlers）
- `stdout`：`logging.StreamHandler`，level=`INFO`，输出到 `sys.stdout`，formatter=`default`。
- `ps_file`（可选）：`logging.handlers.RotatingFileHandler`，level=`INFO`，写入 `path` 指定的文件，`maxBytes=10MB`（可由 `LOG_MAX_SIZE` 环境变量覆盖，单位 MB），`backupCount=5`（可由 `LOG_BACKUP_COUNT` 环境变量覆盖）。

### 3.4 默认 formatter
`default` formatter 格式为：
```
%(asctime)s - %(levelname)s - %(name)s - %(filename)s:%(lineno)d - %(message)s
```
即包含时间、级别、logger 名、文件名与行号。

### 3.5 根 logger 设置
`deepwiki` logger 的 level 默认为 `INFO`，`propagate=False`，避免消息向 root logger 冒泡。

### 3.6 环境变量
| 变量 | 作用 | 默认值 |
|---|---|---|
| `LOG_FILE_PATH` | 日志文件路径 | `<api>/logs/application.log` |
| `LOG_MAX_SIZE` | 单文件大小（MB） | `10` |
| `LOG_BACKUP_COUNT` | 保留备份数 | `5` |
| `NODE_ENV` | 非 `production` 时启用 watchfiles 热重载（排除 `logs/*`） | — |

### 3.7 使用模式
各模块典型用法：
```python
from api.logger import get_logger
logger = get_logger(__name__)
logger.info("...")
logger.warning("...")
logger.error("...", exc_info=True)
```
在 `api/main.py` 中额外对第三方 logger `watchfiles.main` 单独设置了 `DEBUG` 级别以便开发时观察文件路径。

## 4. 约定与约束

- **统一入口**：业务代码应通过 `api.logger.get_logger` 获取 logger，而非直接 `logging.getLogger`（除 `main.py` 中对第三方 logger 的个别调整外）。
- **命名空间**：logger 名称以 `deepwiki` 为根，子模块通过 `__name__` 或显式字符串（如 `"chat"`）派生，便于按模块过滤日志级别。
- **默认级别**：`INFO` 是全局默认级别，`DEBUG` 仅在需要时显式开启（如 `watchfiles.main`）。
- **结构化字段**：当前 formatter 仅输出固定字段（时间、级别、名称、文件、行号、消息），未使用 JSON 结构化日志；如需结构化输出需修改 formatter 或通过外部 `log_cfg.json` 替换。
- **文件轮转**：默认启用 `RotatingFileHandler`，轮转阈值与备份数量可通过环境变量覆盖；`_ensure_handler_dirs` 保证文件目录存在。
- **前端无独立日志系统**：Next.js 前端（`src/`）未集成专用日志框架，浏览器端调试依赖控制台输出，不属于本仓库后端日志体系范畴。