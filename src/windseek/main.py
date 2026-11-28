"""
FastAPI 应用主入口
"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from windseek.api.v1.router import api_router
from windseek.core.config import settings
from windseek.core.database import close_db, init_db


# 初始化知识库（启动时加载向量数据）
def init_knowledge_base():
    """初始化知识库"""
    try:
        from windseek.rag.vector_store import VectorStoreService
        vs = VectorStoreService()
        vs.load_document()
        print("✅ 知识库初始化完成")
    except Exception as e:  # noqa: BLE001 - 启动阶段知识库为可选能力，失败不影响服务启动
        print(f"⚠️ 知识库初始化失败: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    print(f"🚀 启动 {settings.APP_NAME} v{settings.APP_VERSION}")
    
    # 初始化数据库
    await init_db()
    print("✅ 数据库连接成功")
    
    # 预热 Agent：复用 FastAPI 主事件循环，避免跨线程/跨事件循环持有异步工具对象。
    try:
        from windseek.agent.manager import agent_manager
        app.state.agent_warmup_task = asyncio.create_task(agent_manager.warmup_async())
        print("✅ Agent 预热已启动（后台初始化中）")
    except Exception as e:  # noqa: BLE001 - 预热失败时降级为请求时初始化，不阻断启动
        print(f"⚠️ Agent 预热启动失败: {e}")

    # 初始化知识库
    # init_knowledge_base()
    
    yield
    
    # 关闭共享异步 HTTP 客户端与数据库连接。
    try:
        from windseek.llm.factory import close_model_clients
        await close_model_clients()
    except Exception as e:  # noqa: BLE001 - 关闭阶段需尽最大努力释放资源
        print(f"⚠️ 模型 HTTP 客户端关闭失败: {e}")
    await close_db()
    print("👋 应用已关闭")


# 创建 FastAPI 应用
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="windseek 知识与问答平台",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/", tags=["根路径"])
async def root():
    """根路径"""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "redoc": "/redoc"
    }


@app.get("/health", tags=["健康检查"])
async def health_check():
    """健康检查接口"""
    return {"status": "healthy", "app": settings.APP_NAME, "version": settings.APP_VERSION}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("windseek.main:app", host="0.0.0.0", port=8000, reload=settings.DEBUG, timeout_keep_alive=60)
