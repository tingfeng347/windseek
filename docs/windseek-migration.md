# windseek 增强版迁移记录

最后更新：2026-11-28。规格有效；代码迁移与提交整理完成；离线、隔离环境及真实 MySQL 应用接口验收通过，模型服务联调未运行。

## 目标与基线

将相邻 `windseek` 仓库的完整前后端实现迁入本仓库，保留本仓库 Git 历史。源仓库只读，不推送远程。

- 需求原文：[用户输入](01-inputs/user-prompts.md)。
- 目标基线：`224933b`，分支 `main`；已有唯一工作区修改为 `README.md`。
- 源基线：`704604b`，分支 `main`，开始时工作区干净。
- 两边分别有 101 / 109 个受 Git 管理的文件。同路径内容相同 8 个、变化 38 个；源独有 63 个，目标独有 55 个。后端改名、目录搬迁也计入独有文件。

## 对比结论

| 范围 | 原 zst-agent | windseek 增强版及迁移决定 |
| --- | --- | --- |
| 后端组织 | 根目录 `app/agent/model/rag/utils` | 完整采用 `src/windseek/`，通过 Hatch 安装包；入口为 `windseek.main:app` |
| 依赖 | Python 3.12、较宽版本范围 | Python 3.11，采用源 `pyproject.toml` 和 `uv.lock` 的固定版本 |
| 知识库 | 所有文件共用 `data/` 和根目录 `chroma_db/` | 多知识库文件、向量、MD5、会话绑定隔离；默认目录 `data/knowledge_bases/default/` 与 `data/chroma_db/` |
| MCP | 代码内工具配置 | 管理员配置本地 stdio / 远端 Streamable HTTP，密钥脱敏，连接测试，会话工具选择 |
| 聊天与检索 | 旧版 Agent 和混合检索 | 同步新流式聊天、知识库选择、MCP 选择、异步 Agent 和重排序实现 |
| 前端 | 原登录、工作台、聊天和知识库页面 | 整体采用增强版页面、样式、资源、路由、状态和 API，包含 MCP 管理页 |
| 模型 | 百炼兼容端点、共用 `DASHSCOPE_API_KEY` | 源实现分开配置聊天、Embedding 和 Reranker；本机已有凭据按新键映射，继续使用原服务及模型 |
| 数据库 | `app.models`，用户及聊天表 | 模型导入改为 `windseek.models`；保留现有数据库、JWT 密钥及用户聊天数据，不执行建表、删表或 SQL 初始化 |
| 验证 | 无受管理的测试 | 同步 7 项知识库/MCP 回归测试和独立 RAG 评估入口；收费评估不运行 |

用户模型移除了应用层 `avatar` 字段；旧数据库中的可空列无需删除即可保留数据。旧的 `scripts/init_db.sql` 包含 `DROP TABLE`，随被替代实现移除，迁移不执行此脚本。

## 迁移边界与不变量

1. 以源 Git 管理的代码、依赖锁文件、配置示例、提示词、测试及前端资源为迁移对象；不复制源 `.git`、`.env`、依赖目录、向量库、知识文档、索引缓存或运行日志。源误跟踪的 `src/windseek/data/logs/agent_20261002.log` 也不迁入。
2. 本仓库 `.git`、远程配置和历史保留。原 README 修改、原配置、知识文件和向量库在修改前备份到 `.git/windseek-migration/20261128/`，备份不提交。
3. 本地 `.env` 的数据库、JWT、模型端点和现有密钥保留。若新键不存在，使用本地旧值补充 `DEEPSEEK_API_KEY`、`EMBEDDING_API_KEY` 和 `EMBEDDING_MODEL_BASE_URL`，不读取或复制源私密配置。
4. 原 5 份知识文档迁入默认知识库，原向量库迁入新默认向量目录；迁移时先核对全部文件字节摘要。旧向量的 `source` 实际仍指向 `/home/tingfeng/code/zst_agent/data/`，因此通过 Chroma 原生接口只将元数据路径更新为新目录。293 个切片与现有文件的完整分片集合一致，补回对应 5 条 MD5 记录；向量数值、文档正文和 ID 更新前后完全一致。不重新向量化，不触发模型收费。
5. 完整替换旧代码路径，不另建旧入口兼容层；保留源 Python 包名及前端存储键，减少复制后的额外改动。
6. 对源仓库的必要差异限于迁移文档、README 的本仓库说明，以及补充本地数据/密钥/构建缓存的 Git 忽略规则。

## 任务与提交

| 步骤 | 内容 | 状态 |
| --- | --- | --- |
| 对比 | 文件清单、功能差异、运行入口、模型与数据布局 | 已完成 |
| 后端提交 | 同步后端、配置、依赖、测试、评估；移除被替代代码；保全并迁移本地数据 | 已提交 `a3aed7d` |
| 前端提交 | 同步全部增强页面、组件、资源、API 与锁文件；移除旧构建临时文件 | 已提交 `8296838` |
| 文档提交 | 更新启动说明、迁移证据与恢复位置 | 随本文档更新提交完成；提交编号见 `git log -3 --oneline` |

## 验证与实际结果

- 源基线：`../windseek/.venv/bin/python -m unittest discover -s ../windseek/tests -v`，7/7 通过；包括实际 stdio MCP 子进程列举工具。数据库、聊天模型、Embedding 和远端 MCP 未联调。
- CodeGraph：现有索引连续两次报告 `no such table: unresolved_refs`，已改用实际源码、Git 文件清单和测试核对。
| 检查 | 实际结果 | 本地证据 / 说明 |
| --- | --- | --- |
| Python 安装 | `uv sync --frozen` 通过，安装本仓库可编辑包和 164 个依赖 | Python 3.11.15；首次离线安装缺少缓存，随后按同一锁文件联网补齐，未改锁文件 |
| Ruff | `uv run --no-sync ruff check .` 通过 | `.git/windseek-migration/20261128/backend-validation.log` |
| 后端回归 | `uv run --no-sync python -m unittest discover -s tests -v`，7/7 通过 | 同上；包括真实本地 stdio MCP 工具枚举 |
| Python 编译 | `python -m compileall -q src tests eval` 通过 | 未执行 RAG 评估脚本 |
| HTTP 和配置 | 6 次 ASGI 请求通过；OpenAPI 共 33 个路径；关键路由存在；未登录访问受保护接口被拒绝 | `http-validation.log`、`smoke_checks.py`；确认包从本仓库加载，本地数据库 / JWT / 模型旧配置值全部保留 |
| 前端依赖 | `npm ci --no-audit --no-fund` 通过 | npm 提示 3 个依赖安装脚本被当前策略阻止，实际类型检查和构建正常，无需放宽策略 |
| 前端类型与构建 | `npm run type-check` 与 `npm run build` 通过 | Vite 构建 1660 个模块；锁文件未被安装过程修改 |
| 浏览器集成 | 生产构建预览 + 实际 FastAPI + 隔离 SQLite：登录、工作台、知识文件列表、新建知识库、聊天页与 MCP 管理页均通过 | `browser-validation.json`、7 张 PNG；使用临时 JWT 密钥与内存数据库，未修改真实用户数据 |
| 旧模型字段兼容 | 隔离数据库保留额外可空 `avatar` 列时，密码登录、用户读取、工作台 ORM 查询正常 | `browser_backend.py` 与工作台截图；不等于真实 MySQL 迁移验证 |
| 页面检查 | 已检查桌面页面无横向溢出和已记录的 JS 错误，390×844 注册页无横向溢出 | `register-mobile.png`；未声称所有页面、所有屏幕尺寸均验证 |
| 源码一致性 | 108 个源受管理文件全部存在，仅 README 和 `.gitignore` 有明确必要差异；其余 106 个逐字节一致 | `baseline.json`；源误跟踪运行日志被排除，源工作区仍干净 |
| 本地数据 | 5 份文档字节摘要一致；293 个向量的 ID、正文、数值一致，仅更新路径元数据并补回 MD5 | `vector-relocation.json`、`relocate_vectors.py`；原始向量库完整保存在备份压缩包 |

`backend-validation.log` 末尾还保留首次临时验收脚本误用不存在方法的失败记录；已按实际公开方法修正，最终 HTTP / 配置结论以 `http-validation.log` 为准。这不是业务源码故障。

规范视角自查：没有复制源私密配置、运行日志、依赖目录或索引缓存；补充忽略 MCP 含密钥配置文件、旧日志和构建缓存。需求视角自查：完整采用源前后端、配置、提示词、测试及依赖，旧入口和过期初始化脚本已移除。此次为同一执行者自查，未声称独立审查。

迁移提交时的验收限制：当时本机未监听 MySQL 3306，未进行真实 MySQL、聊天模型、Embedding、远端 MCP 联调；未运行可能收费的 RAG 评估。原隔离浏览器服务均已停止。随后按用户要求启动了真实服务，MySQL 验证结果如下。

## 后续：修正本地 MySQL 认证

2026-11-28，用户要求启动项目更新 README 截图，随后要求修正数据库认证。前端运行于 `127.0.0.1:3000`，后端运行于 `127.0.0.1:8000`，系统 `mysqld.service` 已启动。

- 故障复现：`.git/local-run/check_database.py` 使用应用实际配置连接 MySQL，返回错误码 `1045`。仅检查 `/health` 无法发现该问题，因为 ORM 在首次查询时才建立数据库连接。
- 根因：迁移前 `.env.example` 中的 MySQL 凭据已经更新，但本机 `.env` 仍保留旧密码。备份中的配置示例可连接当前实例及已有 `zst_agent` 数据库，四张业务表均存在。
- 修正：备份原 `.env` 到 `.git/local-run/.env.before-database-fix`，只修改本地 `MYSQL_PASSWORD`，文件权限维持 `0600`；其他配置值不变。未重置 MySQL 账号密码、未创建或删除数据库 / 表 / 用户。
- 运行：只重启本项目后端，使缓存的 Settings 重新加载；前端继续运行。当前进程和日志位置见 `.git/local-run/processes.json`，前端日志为 `frontend.log`，后端日志为 `backend.log`。
- 验收：原 SQL 连接复现命令变为通过；真实 HTTP 经 Vite 代理完成原管理员密码登录，用户信息、工作台统计、工作台用户信息、知识文件、聊天会话、MCP 管理列表全部返回 200，另检查后端健康接口，共 8 项通过。5 份知识文件均正确标为已向量化。
- 证据：`.git/local-run/database-fix.json`、`live-api-validation.json`；均不含数据库密码或 JWT。登录验证正常增加了一次既有管理员登录计数和登录日志，没有新增验收账号。
- 范围：没有修改应用源码、依赖或 README。此次仅修正本地环境配置，因此以真实 SQL 和 HTTP 复验为准；没有重复运行无关单元测试，也没有调用聊天模型、Embedding 或远端 MCP。

## 后续：统一展示名称为 windseek

2026-11-28，按用户要求统一使用小写 `windseek` 作为项目展示名。

- 本地配置：只将 `.env` 的 `APP_NAME` 改为 `windseek`，其他配置值和 `0600` 文件权限均保持不变；更名前的配置备份在 `.git/local-run/.env.before-branding`。
- 项目说明：README 标题改为 `windseek`，简介改为当前知识与问答平台能力说明；其余启动内容保持不变。
- 已有正确配置：前端 Logo、登录注册页、页面标题、后端默认 `APP_NAME` 和 `.env.example` 已为 `windseek`，无需重复修改。数据库名、实际目录和历史原始输入不作为展示名称更改。
- 生效验证：已重启本项目后端，根接口 `name`、健康接口 `app`、OpenAPI `info.title` 和前端 HTML 标题均为 `windseek`。前端继续运行，无需重新构建。
- 本地证据：`.git/local-run/branding-verification.json`；没有修改应用源码或依赖，因此未重复运行单元测试。

## 恢复与继续修改

- 本地备份入口：`.git/windseek-migration/20261128/`，包含迁移前快照、README 原文及 patch、文件摘要和决策轨迹。
- 后端修改入口：`src/windseek/`；知识库配置：`config/chroma.yml`；前端：`frontend/src/`。
- 迁移阶段已按后端、前端、启动文档整理三个提交，未推送远程；本地 MySQL 认证的后续修正记录见上节。目前真实前后端和 MySQL 保持运行，供用户更新截图；后续关闭或重启本项目进程时以 `.git/local-run/processes.json` 为准，不要执行旧版删表脚本。
