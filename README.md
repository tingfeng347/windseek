# windseek

**把知识资料、持续对话与 Agent 工具放在同一个工作区。**

windseek 是基于 **FastAPI + Vue 3** 的知识与问答平台，集成多知识库、混合检索 RAG、流式聊天、附件分析和可配置 MCP 服务。可以用于内部资料问答、产品知识助手和个人知识管理；知识内容可按自己的业务替换。

[功能](#功能一览) · [界面](#界面预览) · [启动](#本地启动) · [使用](#使用指南) · [目录](#项目结构) · [开发检查](#开发检查)

![windseek 工作台](docs/images/dashboard.png)

## 功能一览

| 模块 | 当前实现 |
| --- | --- |
| 智能问答 | SSE 增量输出、Markdown 展示、上下文对话、快捷提问、重复发送消息与会话历史 |
| 多会话 | 新建、切换、删除和清空对话；回答中的会话显示状态，切换会话时保留各自的流式内容 |
| 工具面板 | 输入框旁的 `+` 或 `/` 命令面板，可新建对话、上传附件、选择知识库和 MCP 服务 |
| 多知识库 | 创建、重命名和删除知识库；分别保存文件、向量索引与 MD5 记录，会话绑定所选知识库 |
| 文档管理 | TXT、Markdown、PDF、CSV、DOCX 解析；多文件上传、文件搜索、向量化状态、文件删除和向量数据库优化 |
| 混合检索 RAG | Chroma 向量召回与 BM25 并行检索，RRF 融合、异步 Reranker 重排序；BM25 索引缓存与变更失效 |
| 问题路由 | 混合模式区分知识检索、实时信息、系统内查询和直接回答；本地工具可查询当前知识库文件数量与名称 |
| 附件分析 | 点选或拖入图片、文档；文档提取正文后交给聊天模型，图片以多模态请求发送，支持预览与移除 |
| MCP 扩展 | 管理员配置本地 stdio / 云端 Streamable HTTP 服务，启停、编辑、删除、连接检测和工具枚举；聊天中可指定服务 |
| 过程展示 | 展示工具调用、知识检索与重排序步骤，可展开查看输入、结果和耗时 |
| 账号与权限 | 用户名 / 邮箱登录、注册、JWT 访问与刷新令牌；个人资料、修改密码、登录日志；管理员用户管理 |
| 工作台与主题 | 按角色展示统计、快捷入口和最近会话；浅色 / 深色主题切换并保存偏好 |

知识库按**知识库 ID**隔离数据，聊天记录按用户归属校验；当前知识库目录是登录用户共享的资料目录，并非按用户划分的私有知识空间。

## 界面预览

### 登录与注册

![windseek 登录页](docs/images/login.png)

![windseek 注册页](docs/images/register.png)

### 个人中心

维护个人资料、修改密码和查看登录记录。

![个人中心与账号设置](docs/images/profile.png)

### 用户管理

搜索和维护用户，管理账号角色、启用状态与密码。

![管理员用户管理](docs/images/users.png)

### 知识库管理

切换知识库、管理文件、查看向量化状态及存储统计。

![多知识库与文件管理](docs/images/knowledge.png)

### 问答助手

![windseek 流式问答与本地工具调用](docs/images/chat.png)

### 聊天工具面板

在对话中选择知识库、MCP 服务或上传附件。

![聊天工具与知识库选择入口](docs/images/chat-tools.png)

### 本地 MCP 服务

支持启动命令、逐行参数与环境变量，进程在后端所在机器运行。

![stdio MCP 配置表单](docs/images/mcp-stdio.png)

### 云端 MCP 服务

支持 Streamable HTTP URL 与请求头；密钥字段不在管理接口中明文回显。

![Streamable HTTP MCP 配置表单](docs/images/mcp-http.png)

### 深色主题

![深色模式下的问答助手](docs/images/chat-dark.png)

## 技术栈

| 层次 | 技术 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite、Element Plus、Pinia、Vue Router、UnoCSS / SCSS |
| Web 与存储 | FastAPI、Pydantic Settings、Tortoise ORM、MySQL、JWT |
| Agent | LangChain、LangGraph、LangChain MCP Adapters |
| 知识检索 | Chroma、Jieba / BM25、RRF、OpenAI 兼容 Embedding、HTTP Reranker |
| 模型与联网 | 可配置的 OpenAI 兼容聊天服务；示例为 DeepSeek，联网工具可通过 Tavily Remote MCP 接入 |
| 工程 | Python 3.11、uv 锁文件、Ruff、unittest、vue-tsc |

## 本地启动

环境要求：**Python 3.11、uv 0.10+、Node.js 18+、MySQL 8.0+**。默认调用远程模型 API，本地不需要 GPU。

### 1. 安装依赖

在仓库根目录执行：

```bash
uv sync --frozen
cd frontend
npm ci
cd ..
```

### 2. 配置应用与模型

首次配置：

```bash
cp -n .env.example .env
```

编辑 `.env`，已有配置请原位修改。各服务独立配置：

| 配置项 | 用途 |
| --- | --- |
| `APP_NAME` | 展示名称，默认 `windseek` |
| `SECRET_KEY` | JWT 签名密钥，必须设置独立随机值；已有部署更改后旧令牌会失效 |
| `MYSQL_HOST` / `MYSQL_PORT` | MySQL 地址与端口 |
| `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_DATABASE` | 数据库凭据与库名；新配置示例使用 `windseek`，已有部署沿用实际库名 |
| `CHAT_MODEL_NAME` / `CHAT_MODEL_BASE_URL` / `DEEPSEEK_API_KEY` | 聊天模型、兼容端点和密钥；示例为 `deepseek-flash` 与 `https://api.deepseek.com` |
| `EMBEDDING_MODEL_NAME` / `EMBEDDING_MODEL_BASE_URL` / `EMBEDDING_API_KEY` | 文档向量化和问题向量编码；示例为 SiliconFlow `BAAI/bge-m3` |
| `RERANKER_MODEL` / `RERANKER_API_URL` / `RERANKER_API_KEY` | 候选文本重排序；示例为 `BAAI/bge-reranker-v2-m3` |
| `TAVILY_API_KEY` | 可选，启用内置 Tavily Remote MCP 联网工具 |

聊天也可改用其他 OpenAI 兼容服务：同时调整聊天的模型名、Base URL 和 `DEEPSEEK_API_KEY`。虽然变量名保留 DeepSeek，实际用于所配置聊天端点的认证。

注意：

- 配置聊天密钥不会同时配置 Embedding、Reranker 或 MCP 凭据；按所需功能分别填写。
- 现有向量库应继续使用建库时的 Embedding 模型，更换模型需要重新建立对应索引，不能直接复用旧向量。
- 旧版 `DASHSCOPE_API_KEY` 不再被直接读取。使用百炼时，将聊天与 Embedding 所需密钥分别填写到对应配置项。
- `.env` 与 `data/mcp_servers.json` 包含私密配置，均被 Git 忽略。修改 `.env` 后需重启后端。

### 3. 准备数据库与账号

API 启动时初始化数据库连接，**不会自动创建数据库、表或管理员**。

- **已有部署**：沿用 `.env` 中的库名和现有表，不运行旧版清库 SQL。本仓库当前本地演示数据仍使用 `zst_agent` 数据库，公开名称已改为 `windseek`。
- **首次部署**：先在 MySQL 创建 `.env` 指定的空数据库，再按当前 `src/windseek/models/` 初始化表。下面的命令仅用于新建空库，不承担旧库结构升级：

```bash
uv run --no-sync python - <<'PY'
import asyncio
from tortoise import Tortoise
from windseek.core.database import close_db, init_db

async def main():
    await init_db()
    try:
        await Tortoise.generate_schemas(safe=True)
    finally:
        await close_db()

asyncio.run(main())
PY
```

首次部署可先通过注册页创建用户；需要管理员权限时，由数据库维护者将该用户的 `users.is_superuser` 设置为 `1`，重新登录。

**现有本地演示库账号**：`admin` / `admin123`。这是当前保留数据库中的账号，不是应用启动时自动生成的通用默认账号；部署到其他环境请使用自己的账号和密码。

### 4. 启动后端

在仓库根目录执行：

```bash
uv run --no-sync uvicorn windseek.main:app --host 127.0.0.1 --port 8000
```

- Swagger UI：<http://127.0.0.1:8000/docs>
- ReDoc：<http://127.0.0.1:8000/redoc>
- 健康检查：<http://127.0.0.1:8000/health>

健康检查只表示 API 进程可响应，不代表数据库查询或外部模型已验证可用。

### 5. 启动前端

另开终端：

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 3000 --strictPort
```

访问 **<http://127.0.0.1:3000/>**。开发环境中 `/api/v1` 由 Vite 代理到后端。浏览器登录状态使用 `windseek-auth` / `windseek-user` 存储键，旧版本升级后可能需要重新登录。

生产前端可通过 `npm run build` 生成 `frontend/dist/`，部署时需自行配置 SPA 路由回退、`/api/v1` 反向代理，并允许 SSE 持续传输。

## 使用指南

### 从资料到问答

1. 管理员进入「知识库」，选择默认知识库或创建业务知识库。
2. 上传 TXT、MD、PDF、CSV 或 DOCX，点击「向量化知识库」，刷新并核对文件状态。
3. 进入「问答助手」，点击输入框旁 `+`，在「知识库」中选择资料范围。
4. 新建会话后提问，回答会逐步显示；检索或工具步骤可展开查看输入、结果与耗时。
5. 会话绑定知识库；切换到不同知识库时使用新会话，避免在同一上下文混用资料。

默认知识库不能重命名或删除；其他知识库有关联会话时，需要先删除关联会话才能删除知识库。文件删除会同时清理对应向量和 MD5 记录。

### 工具与附件

- **命令面板**：点击 `+` 或在输入框以 `/` 开头，选择新对话、附件、知识库或 MCP。
- **本地查询**：例如「系统里现在有多少个知识库文档？」，Agent 可调用本地工具读取当前知识库信息。
- **MCP**：管理员在「系统管理 → MCP 配置」添加服务并检测连接；聊天时可指定某个已启用服务。不指定服务时，后端会尝试加载已启用的配置服务，以及已配置密钥的内置 Tavily 工具。
- **附件**：支持 PNG / JPEG / WEBP 和 TXT / MD / PDF / CSV / DOCX，单个附件最多 10 MiB；文档最多提取 100,000 个字符，超过部分截断。图片分析取决于当前聊天模型是否支持图像输入。

聊天 API 提供 `hybrid` 与 `web` 两种实际处理逻辑：前者进行问题路由，按需使用本地知识库；后者走 Agent 与可用网络工具。当前聊天页面主要通过知识库和工具面板组织操作，没有单独的检索模式切换器。

### 权限范围

| 角色 | 可执行操作 |
| --- | --- |
| 登录用户 | 问答和附件分析、管理自己的会话、读取知识库列表 / 文件与统计、使用已启用 MCP、维护个人资料和密码、查看自己的登录日志 |
| 管理员 | 以上功能，以及知识库增删改、文件上传 / 删除 / 向量化 / 优化、MCP 配置与连接检测、用户增删改、启停账号与重置密码 |

## 项目结构

```text
src/windseek/
  main.py                 FastAPI 入口与生命周期
  api/                    HTTP 路由、鉴权与依赖注入
  core/                   环境配置、MySQL、JWT 与密码安全
  models/                 用户、登录日志、会话与消息模型
  schemas/                请求 / 响应定义
  services/               认证、用户、工作台、聊天、知识库与 MCP 配置
  agent/                  Agent、工具装配、本地工具与 MCP 客户端
  rag/                    向量存储、混合召回、问题路由与回答
  llm/                    聊天、Embedding 与异步 Reranker 客户端
  utils/                  文档解析、路径、日志与提示词加载
frontend/src/
  pages/                  登录注册、工作台、问答、知识库、个人与系统管理
  stores/                 认证、用户、会话与主题状态
  api/                    前端 API 客户端
  layouts/                主布局、导航与主题入口
config/                   chroma.yml、提示词配置与模板
data/                     本地业务文件与索引，不提交私密配置和知识资料
tests/                    知识库隔离、会话绑定、MCP 与权限回归
eval/                     独立 RAG 评估脚本与样本
docs/images/              README 当前界面实拍
```

数据位置：

| 内容 | 默认路径 |
| --- | --- |
| 默认知识文档 / MD5 | `data/knowledge_bases/default/` |
| 默认向量索引 | `data/chroma_db/` |
| 其他知识文档 / 向量 | `data/knowledge_bases/<id>/` / `data/knowledge_vectors/<id>/` |
| 知识库目录 / 会话绑定 | `data/knowledge_bases.json` / `data/knowledge_session_bindings.json` |
| 管理员 MCP 配置 | `data/mcp_servers.json` |
| 用户、登录日志、聊天 | `.env` 指定的 MySQL 数据库 |

## 开发检查

```bash
uv run --no-sync ruff check .
uv run --no-sync python -m unittest discover -s tests -v
cd frontend
npm run type-check
npm run build
```

现有 7 项后端回归覆盖知识库文件 / 向量 / MD5 隔离、会话绑定、真实本地 stdio MCP 工具枚举、指定 MCP 服务选择、密钥脱敏与管理员权限。

`eval/ragas_eval_compare.py` 为独立 RAG 评估入口，可能调用收费模型，不包含在以上普通回归命令中。

## 常见问题

- **出现 `401 invalid_api_key`**：分别核对聊天、Embedding、Reranker 的密钥和端点，修改后重启后端。只换聊天密钥不能修复另一个服务的认证。
- **能打开页面，但登录或统计失败**：检查 MySQL 服务、目标数据库和表，以及 `.env` 中的数据库凭据。
- **文件上传了但未参与检索**：上传与向量化是两个步骤，确认文件状态和 Embedding 服务；切换模型后需重新建索引。
- **Word 或 PDF 解析失败**：使用 DOCX；旧 `.doc` 虽在页面和扩展名配置中出现，当前解析器尚不支持。扫描版 PDF 没有 OCR 流程，需先提取为可读文本。
- **MCP 本地命令连接失败**：命令在后端机器执行，检查其运行环境、依赖、参数与访问范围，再用配置页检测连接。

增强版迁移、保留数据与本地验证记录见 [迁移记录](docs/windseek-migration.md)。
