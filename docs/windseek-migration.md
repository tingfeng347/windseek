# windseek 增强版迁移记录

最后更新：2026-11-29。规格有效；代码迁移与提交整理完成；离线、隔离环境、真实 MySQL 应用接口与 DeepSeek 页面流式聊天验收通过；README 与 11 张界面截图已更新。Embedding、Reranker 与远端 MCP 未在本轮进行真实联调。

## 目标与基线

将相邻 `windseek` 仓库的完整前后端实现迁入本仓库，保留本仓库 Git 历史。源仓库只读，不推送远程。

- 需求来源：本次迁移会话；原始输入记录已从当前工作区移除，不再保留失效链接。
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

## 后续：DeepSeek 聊天配置生效验证

2026-11-28，按用户要求修正过期聊天密钥并改用 DeepSeek。

- 本地 `.env` 仅修改 `CHAT_MODEL_NAME`、`CHAT_MODEL_BASE_URL`、`DEEPSEEK_API_KEY`，使用用户提供的凭据；文件继续由 Git 忽略，权限为 `0600`。原配置备份为 `.git/local-run/.env.before-deepseek`。
- 模型发现与最小聊天请求均返回 200，配置模型为 `deepseek-flash`；本次续作核对到后端已运行于 PID `205037`，无需再次重启。
- 通过真实前端登录，创建截图专用临时会话，发送「系统里现在有多少个知识库文档？请列出文件名，不要显示服务器路径。」。实际 SSE 返回 200、`text/event-stream`，包含 `session_id`、`process`、`content`、`done` 和最终 `[DONE]`；页面显示本地知识库工具完成，回答列出实际 5 份文件，未出现旧的认证错误。
- 只切换聊天配置，未更换 Embedding 模型或重建既有向量。该问题走系统工具，不证明语义向量检索、重排序或联网工具已经联调通过。
- 无密钥证据：`.git/local-run/deepseek-switch.json`、`.git/local-run/readme-capture/chat-verification.json`。截图结束后只删除本轮创建的临时会话，原有会话 ID 集合保持一致。

## 后续：按当前功能更新 README 与实拍截图

2026-11-28，用户要求根据增强后的实际代码更新 README，包括当前页面截图。

- 工作基线：`9426908`，本轮开始时工作区干净；源仓库仍只读。
- 目标：核对当前路由、业务代码和配置；实拍登录、工作台、聊天、知识库与 MCP 管理页面；更新功能、操作和启动说明；公开图片不得包含 API 密钥、令牌或个人联系方式。
- 验收入口：真实前端 `127.0.0.1:3000` 与后端 `127.0.0.1:8000`；通过浏览器操作和真实 SSE 对话核对聊天模型生效，检查 README 图片引用和截图内容。
- 结果：已完成。README 按代码重写功能一览、技术栈、模型独立配置、首次空库准备、演示账号、使用流程、角色权限、项目结构与常见问题；更明确说明共享知识库范围、旧 `.doc` 尚未支持、图片分析依赖模型能力，未将配置入口写为真实外部服务联调通过。
- 截图：`docs/images/` 共 8 张 1440 × 960 PNG，包括登录、工作台、真实问答、工具面板、深色问答、知识库、stdio MCP 表单与 HTTP MCP 表单。逐张人工查看，文字、表格与弹窗完整；无 API 密钥、JWT、个人联系方式或服务器绝对路径。PNG 经过无损优化，合计 2,278,419 字节，像素摘要复验一致。
- 文档检查：Markdown 解析通过；8 个图片引用均存在且可解码，全部本地文件链接有效；本地 HTML 预览实际加载全部 8 张图片，无横向溢出，已查看首屏。6 个可执行命令块通过 Bash / Python 语法检查。新增空库初始化示例在临时 SQLite 执行并验证生成 `users`、`login_logs`、`chat_sessions`、`chat_messages`，没有在现有 MySQL 执行建表操作。保留 README 原 CRLF 行尾，以 `git -c core.whitespace=cr-at-eol diff --check` 检查通过。
- 数据与运行：未上传或更改知识文件，未保存 MCP 示例配置；原有 1 个会话保留，截图临时会话已删除。只读源仓库仍干净，前后端和 MySQL 保持运行。没有修改业务代码或依赖，因此未重复执行已通过的整套构建与回归。
- 本地证据：`.git/local-run/readme-capture/` 中的 `chat-verification.json`、`readme-validation.json`、`readme-render-verification.json`、`schema-example-verification.json` 和 `cleanup.json`。截图专用浏览器独立运行，完成后停止并移除含登录状态的临时浏览器配置目录。
- 自查：规范视角确认本轮仅修改 README、既有实施记录和截图资源，无私密配置进入版本管理；需求视角确认功能来自实际路由与业务代码，截图来自当前真实服务。此为同一执行者自查，不声称独立审查。

## 提交与 PR 交付

2026-11-28，用户要求「提交并推送，可以拆分多个pr」。

- 已同步远端状态：本地原有 5 个提交尚未推送，远端 `main` 没有新增分叉；GitHub 仓库已更名为 `tingfeng347/windseek`。
- 交付采用一个完整迁移 PR，保留后端、前端、启动文档、数据库验证和名称统一的原有分项提交，另补 README 与截图提交。前后端依赖同一版本，合并后形成完整可运行基线。
- 保留提交前观察到的 `docs/01-inputs/user-prompts.md` 删除状态，移除本文对它的链接；本地 `.env`、知识文档、向量库与运行证据不进入提交。
- 发布前检查通过：8 张截图和当前 Markdown 文件链接有效，业务代码与此前已验证提交一致，检查 101 个待发布历史 blob 未发现本机私密凭据；提交前结果位于 `.git/local-run/readme-capture/pre-push-validation.json`。
- 发布以远端分支 SHA 与 PR 实际返回结果为准；不自动合并 PR，也不改写远端 `main`。

## 后续：完善全站界面展示

用户要求删除 README 中介绍截图日期、视口和演示过程的说明，并补充登录及其他功能页面，避免项目展示集中在 RAG。

- 交付基线：PR #1 已合并，新的文档分支从 `origin/main` 的 `7ef14a3` 建立。
- 调整范围：删除指定说明；首页主图改为工作台；登录、注册、个人中心、用户管理及原有功能截图直接展示，不放入折叠区。
- 截图范围：刷新登录与工作台，新增注册、个人中心及用户管理；仅操作页面读取和导航，公开图片遮盖联系方式等个人信息。
- 实施结果：已删除指定说明和截图折叠容器，主图与功能分区覆盖完整工作区；保留既有知识库、问答、工具面板、深色主题和两种 MCP 配置截图，现共 11 张。
- 验证：新增及刷新的 5 张截图逐张查看；11 个图片引用全部存在、可解码并在 Markdown 预览中直接加载，无横向溢出；指定说明已消失，本地链接和 Git 空白检查通过。个人中心和用户管理的联系方式仅在图片内遮盖，未修改 DOM、个人资料或账号数据。
- 变更边界：只修改 README、实施记录与图片；业务代码、模型配置、知识库和既有聊天记录不变。浏览器正常登录产生一次登录计数和日志，没有注册新用户或保存任何表单。截图专用浏览器和含登录状态的临时配置目录在完成后清理，前后端继续运行。
- 证据：`.git/local-run/gallery-refresh/validation.json`、`render-verification.json`、`profile-masks.json` 与 `users-masks.json`；本轮为文档和资源调整，不重复运行整套业务构建及回归测试。

## 恢复与继续修改

- 本地备份入口：`.git/windseek-migration/20261128/`，包含迁移前快照、README 原文及 patch、文件摘要和决策轨迹。
- 后端修改入口：`src/windseek/`；知识库配置：`config/chroma.yml`；前端：`frontend/src/`。
- 迁移阶段已按后端、前端、启动文档整理三个提交，未推送远程；本地 MySQL 认证的后续修正记录见上节。目前真实前后端和 MySQL 保持运行，供用户更新截图；后续关闭或重启本项目进程时以 `.git/local-run/processes.json` 为准，不要执行旧版删表脚本。
