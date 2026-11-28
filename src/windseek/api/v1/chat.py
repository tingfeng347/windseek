"""
聊天 API - 支持流式输出和思考过程
"""
import asyncio
import base64
import json
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse

from windseek.api.deps import get_current_user
from windseek.models.user import User
from windseek.schemas.chat import (
    ChatMessageSchema,
    ChatRequest,
    ChatSessionSchema,
    CreateSessionRequest,
)
from windseek.schemas.response import ResponseModel
from windseek.services.chat_service import ChatService
from windseek.services.knowledge_bases import KnowledgeBases
from windseek.services.mcp_configs import MCPConfigs
from windseek.utils.file_handler import (
    SUPPORTED_DOCUMENT_EXTENSIONS,
    extract_text_from_file,
)
from windseek.utils.logger_handler import logger

router = APIRouter()

_MAX_CHAT_ATTACHMENT_BYTES = 10 * 1024 * 1024
_IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
_IMAGE_SUFFIX_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def _extract_attachment_text(content: bytes, suffix: str) -> tuple[str, bool]:
    """在线程池中完成临时文件写入和文档解析，避免阻塞事件循环。"""
    temp_path = ""
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            temp_file.write(content)
            temp_path = temp_file.name
        return extract_text_from_file(temp_path)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


def _normalize_search_mode(search_mode: str | None) -> str:
    """统一检索模式入参，web / hybrid 两种实际逻辑。"""
    if search_mode == "web":
        return "web"
    return "hybrid"


@router.post("/stream", summary="流式聊天")
async def chat_stream(request: ChatRequest, current_user: User = Depends(get_current_user)):
    """
    流式聊天接口（SSE）
    
    返回的数据类型：
    - content: 回答内容（逐字输出）
    - done: 完成标记
    - session_id: 会话ID
    """
    chat_service = ChatService(user_id=current_user.id)
    try:
        KnowledgeBases.get(request.knowledge_base_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if request.mcp_server_id:
        try:
            mcp = MCPConfigs.get(request.mcp_server_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not mcp.get("enabled", True):
            raise HTTPException(status_code=400, detail="MCP 服务未启用")
    if request.session_id:
        session = await chat_service.get_session(request.session_id)
        if not session or KnowledgeBases.session_base(request.session_id) != request.knowledge_base_id:
            raise HTTPException(status_code=400, detail="会话与知识库不匹配，请新建对话")
    
    async def event_generator():
        async for chunk in chat_service.chat_stream(
            message=request.message,
            session_id=request.session_id,
            search_mode=_normalize_search_mode(request.search_mode),
            image_data_url=request.image_data_url,
            base_id=request.knowledge_base_id,
            mcp_server_id=request.mcp_server_id,
        ):
            yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@router.post("/attachment/stream", summary="带附件的流式聊天")
async def chat_attachment_stream(
    file: UploadFile = File(...),
    message: str = Form("请分析这个附件"),
    session_id: str | None = Form(None),
    search_mode: str = Form("hybrid"),
    knowledge_base_id: str = Form("default"),
    mcp_server_id: str | None = Form(None),
    current_user: User = Depends(get_current_user),
):
    """支持图片、TXT、Markdown、PDF、CSV、DOCX 附件分析。"""
    filename = Path(file.filename or "attachment").name
    suffix = Path(filename).suffix.lower()
    content_type = (file.content_type or "").lower()
    content = await file.read(_MAX_CHAT_ATTACHMENT_BYTES + 1)

    if len(content) > _MAX_CHAT_ATTACHMENT_BYTES:
        raise HTTPException(status_code=400, detail="附件大小不能超过 10MB")
    if not content:
        raise HTTPException(status_code=400, detail="附件内容为空")

    chat_service = ChatService(user_id=current_user.id)
    try:
        KnowledgeBases.get(knowledge_base_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if mcp_server_id:
        try:
            mcp = MCPConfigs.get(mcp_server_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not mcp.get("enabled", True):
            raise HTTPException(status_code=400, detail="MCP 服务未启用")
    if session_id:
        session = await chat_service.get_session(session_id)
        if not session or KnowledgeBases.session_base(session_id) != knowledge_base_id:
            raise HTTPException(status_code=400, detail="会话与知识库不匹配，请新建对话")
    image_data_url: str | None = None
    document_text: str | None = None
    document_truncated = False

    image_mime = content_type if content_type in _IMAGE_MIME_TYPES else _IMAGE_SUFFIX_TO_MIME.get(suffix)

    if image_mime:
        encoded_bytes = await asyncio.to_thread(base64.b64encode, content)
        encoded = encoded_bytes.decode("ascii")
        image_data_url = f"data:{image_mime};base64,{encoded}"
    elif suffix in SUPPORTED_DOCUMENT_EXTENSIONS:
        try:
            document_text, document_truncated = await asyncio.to_thread(
                _extract_attachment_text,
                content,
                suffix,
            )
        except Exception as e:
            logger.warning(f"[ChatAttachment] 解析附件失败: filename={filename} | error={e}")
            raise HTTPException(status_code=400, detail=f"附件解析失败: {e}") from e

        if not document_text:
            raise HTTPException(status_code=400, detail="未能从附件中提取到可分析文本")
    else:
        supported = ", ".join(sorted(ext.lstrip(".") for ext in SUPPORTED_DOCUMENT_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"不支持的附件类型。图片支持 PNG/JPEG/WEBP，文档支持 {supported}",
        )

    async def event_generator():
        async for chunk in chat_service.chat_stream(
            message=message.strip() or "请分析这个附件",
            session_id=session_id,
            search_mode=_normalize_search_mode(search_mode),
            image_data_url=image_data_url,
            document_text=document_text,
            attachment_name=filename,
            document_truncated=document_truncated,
            base_id=knowledge_base_id,
            mcp_server_id=mcp_server_id,
        ):
            yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

@router.get("/sessions", response_model=ResponseModel, summary="获取会话列表")
async def get_sessions(limit: int = 20, current_user: User = Depends(get_current_user)):
    """获取当前用户的会话列表"""
    chat_service = ChatService(user_id=current_user.id)
    sessions = await chat_service.get_sessions(limit)
    sessions_data = [dict(ChatSessionSchema.model_validate(s).model_dump(), knowledge_base_id=KnowledgeBases.session_base(s.session_id)) for s in sessions]
    return ResponseModel(code=200, message="success", data=sessions_data)


@router.post("/sessions", response_model=ResponseModel, summary="创建新会话")
async def create_session(request: CreateSessionRequest, current_user: User = Depends(get_current_user)):
    """创建新的聊天会话"""
    chat_service = ChatService(user_id=current_user.id)
    try:
        session = await chat_service.create_session(request.title, request.knowledge_base_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ResponseModel(code=200, message="创建成功", data=dict(ChatSessionSchema.model_validate(session).model_dump(), knowledge_base_id=request.knowledge_base_id))


@router.get("/sessions/{session_id}", response_model=ResponseModel, summary="获取会话详情")
async def get_session(session_id: str, current_user: User = Depends(get_current_user)):
    """获取指定会话的详情和消息历史"""
    chat_service = ChatService(user_id=current_user.id)
    session = await chat_service.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
    
    messages = await chat_service.get_history(session_id)
    
    return ResponseModel(
        code=200,
        message="success",
        data={
            "session": dict(ChatSessionSchema.model_validate(session).model_dump(), knowledge_base_id=KnowledgeBases.session_base(session_id)),
            "messages": [ChatMessageSchema.model_validate(msg).model_dump() for msg in messages]
        }
    )


@router.delete("/sessions/{session_id}", response_model=ResponseModel, summary="删除会话")
async def delete_session(session_id: str, current_user: User = Depends(get_current_user)):
    """删除指定会话"""
    chat_service = ChatService(user_id=current_user.id)
    success = await chat_service.delete_session(session_id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
    
    return ResponseModel(code=200, message="删除成功")


@router.get("/statistics", response_model=ResponseModel, summary="获取聊天统计")
async def get_chat_statistics(current_user: User = Depends(get_current_user)):
    """获取当前用户的聊天统计数据"""
    stats = await ChatService.get_chat_statistics(current_user.id)
    return ResponseModel(code=200, message="success", data=stats)
