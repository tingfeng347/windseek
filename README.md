# zst-agent · windseek 增强版

基于 **FastAPI + Vue 3** 的知识与问答平台

本仓库由原智扫通 Agent 同步升级到 windseek 增强版，包含前后端优化、多知识库隔离和 MCP 配置管理。后端保留增强版的 `windseek` 包名，仓库目录仍为 `zst_agent`。

本次代码差异、迁移决定、验证结果和本地数据恢复位置见 [迁移记录](docs/windseek-migration.md)。

## 现有功能

- 智能问答：Web / Hybrid 两种模式，SSE 流式输出，会话与消息保存，图片和文档附件入口。
- Agent：已有本地知识文件查询工具，以及 Tavily Remote MCP 联网工具。
- RAG：Chroma 向量检索、BM25、RRF 融合与异步重排序。
- 知识库：TXT / Markdown / PDF / CSV / DOCX 文档解析、入库与管理。
- 用户：注册、登录、JWT 双令牌、个人资料、管理员用户管理。
- 工作台：已有登录、会话、知识文件统计及最近会话入口。
- 多知识库：按知识库隔离文件、向量索引和会话绑定，聊天时选择知识库。
- MCP 管理：管理员管理 stdio / Streamable HTTP 服务、测试连接并在聊天时选择工具，接口返回对密钥脱敏。

## 目录

```text
src/windseek/        后端源码（src 布局，安装为 windseek 包）
  main.py            FastAPI 入口
  api/               路由与依赖注入
  core/              配置、数据库、安全
  models/            Tortoise ORM 模型
  schemas/           Pydantic 模型
  services/          业务服务
  agent/             Agent 与本地 / MCP 工具
  rag/               检索与回答服务
  llm/               聊天、Embedding 与 Reranker 客户端
  utils/             通用工具
frontend/            Vue 3 + TypeScript + Element Plus + Pinia
config/              配置：chroma.yml、prompts.yml 与 prompts/ 提示词
data/knowledge_bases/default/ 默认知识库文档（本地数据，不提交 Git）
data/knowledge_bases/<id>/    其他知识库文档（本地数据，不提交 Git）
data/chroma_db/      现有向量库（本地数据，不提交 Git）
data/knowledge_vectors/<id>/  其他知识库向量索引（本地数据，不提交 Git）
eval/                RAG 评估脚本与样本（可能调用收费模型）
```

## 本地启动

环境要求：Python 3.11、uv 0.10+、Node.js 18+、MySQL 8.0+。

### 1. 安装依赖

```bash
uv sync --frozen
cd frontend
npm ci
cd ..
```

运行保留功能不需要 GPU 或额外的硬件依赖安装步骤。

### 2. 配置

首次配置时复制 `.env.example` 为 `.env`，填写数据库、JWT 密钥和模型服务配置。已有 `.env` 不要覆盖。

- `MYSQL_DATABASE` 默认是 `windseek`；已有部署继续使用 `.env` 指定的数据库。本阶段不重建或迁移保留的用户、登录与聊天数据。
- `SECRET_KEY` 必须显式配置；不要把示例值用于正式部署。现有部署修改该密钥会使旧令牌失效。
- 聊天使用 `DEEPSEEK_API_KEY`；知识检索使用 `EMBEDDING_API_KEY` / `RERANKER_API_KEY`；联网工具使用 `TAVILY_API_KEY`。
- 使用百炼等其他 OpenAI 兼容服务时，同时配置聊天与 Embedding 各自的密钥、模型名称和 Base URL。旧版 `DASHSCOPE_API_KEY` 不再直接读取，分别填写到 `DEEPSEEK_API_KEY` 与 `EMBEDDING_API_KEY`；Embedding Base URL 使用 `EMBEDDING_MODEL_BASE_URL`。
- API 服务不自动建表。首次部署需要初始化 `src/windseek/models/` 中的现有模型；当前已有数据库不执行自动清库或建表。

### 3. 启动后端

在项目根目录运行：

```bash
uv run --no-sync uvicorn windseek.main:app --host 127.0.0.1 --port 8000
```

API 文档：http://127.0.0.1:8000/docs

### 4. 启动前端

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 3000 --strictPort
```

访问：http://127.0.0.1:3000/

前端使用相对路径 `/api/v1`，由 Vite 代理到后端。浏览器登录状态使用 `windseek-auth` / `windseek-user` 存储键；更名后可能需要重新登录，但原有账号与聊天数据保留。

## 开发检查

```bash
uv run --no-sync ruff check .
uv run --no-sync python -m unittest discover -s tests -v
cd frontend
npm run build
```

`eval/ragas_eval_compare.py` 是独立的 RAG 评估脚本，可能调用收费模型服务，不属于普通离线回归检查。相关科学计算与文档解析依赖仍为保留功能所需。
