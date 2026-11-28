"""
应用配置模块 - 使用 Pydantic Settings 管理配置
"""
import os
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置类"""
    
    # 应用基础配置
    APP_NAME: str = "windseek"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # 项目根目录
    BASE_DIR: str = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    
    # API 配置
    API_V1_PREFIX: str = "/api/v1"
    
    # JWT 配置
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1800
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # MySQL 数据库配置
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "root"
    MYSQL_PASSWORD: str = "123456"
    MYSQL_DATABASE: str = "windseek"
    
    # CORS 配置
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173", 
        "http://localhost:3000", 
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000"
    ]
    
    # 日志配置
    LOG_LEVEL: str = "INFO"

    # ==================== 模型配置 ====================
    # 模型配置统一由 Pydantic Settings / .env 管理。
    CHAT_MODEL_NAME: str = "deepseek-flash"
    CHAT_MODEL_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_API_KEY: str = ""

    # DeepSeek API 当前不提供 Embedding，因此知识库向量化继续使用
    # OpenAI-compatible Embedding 服务（默认 SiliconFlow BGE-M3）。
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-m3"
    EMBEDDING_MODEL_BASE_URL: str = "https://api.siliconflow.cn/v1"
    EMBEDDING_API_KEY: str = ""

    # Reranker 重排序
    RERANKER_API_URL: str = "https://api.siliconflow.cn/v1/rerank"
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_API_KEY: str = ""

    # Tavily Remote MCP
    TAVILY_API_KEY: str = ""
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    """获取缓存的配置实例"""
    return Settings()


settings = get_settings()
