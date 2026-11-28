"""
聊天相关模式
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """聊天请求"""
    message: str = Field(..., min_length=1, max_length=5000, description="用户消息")
    session_id: str | None = Field(None, description="会话ID")
    knowledge_base_id: str = Field(default="default", description="知识库ID")
    mcp_server_id: str | None = Field(default=None, description="本次请求使用的 MCP 服务ID")
    # 检索模式：web(网络检索)、hybrid(向量+BM25+RRF+重排序)
    search_mode: Literal["web", "vector", "hybrid", "hybrid_bm25_rrf"] | None = Field(
        default="hybrid",
        description="检索模式：web=网络检索(不使用知识库)、hybrid=混合检索",
    )
    image_data_url: str | None = Field(
        default=None,
        max_length=8_000_000,
        pattern=r"^data:image/(png|jpeg|webp);base64,",
        description="聊天图片的 Base64 Data URL，仅用于 DeepSeek 多模态聊天",
    )


class ChatMessageSchema(BaseModel):
    """聊天消息"""
    id: int
    role: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


class ChatSessionSchema(BaseModel):
    """聊天会话"""
    id: int
    session_id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime
    knowledge_base_id: str = "default"

    class Config:
        from_attributes = True


class CreateSessionRequest(BaseModel):
    """创建会话请求"""
    title: str | None = Field(default="新对话", max_length=100)
    knowledge_base_id: str = "default"
