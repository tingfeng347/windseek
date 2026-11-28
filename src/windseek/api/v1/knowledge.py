import asyncio
import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from windseek.api.deps import get_current_superuser, get_current_user
from windseek.models.user import User
from windseek.schemas.response import ResponseModel
from windseek.services.knowledge_bases import KnowledgeBases
from windseek.services.knowledge_service import KnowledgeService
from windseek.utils.file_handler import get_file_md5_hex

router = APIRouter()


class BaseName(BaseModel):
    name: str = Field(min_length=1, max_length=80)


def valid_base(base_id: str = "default") -> str:
    try:
        KnowledgeBases.get(base_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return base_id


@router.get("/bases", response_model=ResponseModel)
async def list_bases(current_user: User = Depends(get_current_user)):
    return ResponseModel(code=200, message="success", data=KnowledgeBases.list())


@router.post("/bases", response_model=ResponseModel)
async def create_base(body: BaseName, current_user: User = Depends(get_current_superuser)):
    try:
        entry = KnowledgeBases.create(body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ResponseModel(code=200, message="创建成功", data=entry)


@router.put("/bases/{base_id}", response_model=ResponseModel)
async def rename_base(base_id: str, body: BaseName, current_user: User = Depends(get_current_superuser)):
    try:
        entry = KnowledgeBases.rename(base_id, body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ResponseModel(code=200, message="已重命名", data=entry)


@router.delete("/bases/{base_id}", response_model=ResponseModel)
async def delete_base(base_id: str, current_user: User = Depends(get_current_superuser)):
    try:
        KnowledgeBases.delete(base_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    from windseek.services.chat_service import ChatService
    ChatService.invalidate_rag_cache(base_id, remove=True)
    return ResponseModel(code=200, message="已删除")


@router.get("/files", response_model=ResponseModel, summary="获取知识库文件列表")
async def get_knowledge_files(base_id: str = Depends(valid_base), current_user: User = Depends(get_current_user)):
    """获取data目录下的知识库文件列表"""
    data_path = KnowledgeService.get_data_path(base_id)

    # 文件扫描与 MD5 计算放到工作线程，避免阻塞 FastAPI 事件循环。
    allowed_types = KnowledgeService.allowed_types()
    vectorized_md5_list = await asyncio.to_thread(KnowledgeService.get_vectorized_md5_list, base_id)
    files = await asyncio.to_thread(
        KnowledgeService.collect_files,
        data_path,
        allowed_types,
        vectorized_md5_list,
    )

    vectorized_count = sum(1 for f in files if f["is_vectorized"])

    return ResponseModel(
        code=200,
        message="success",
        data={
            "files": files,
            "total_count": len(files),
            "vectorized_count": vectorized_count
        }
    )


@router.post("/upload", response_model=ResponseModel, summary="上传知识库文件")
async def upload_knowledge_file(
        file: UploadFile = File(...),
        base_id: str = Depends(valid_base),
        current_user: User = Depends(get_current_superuser)
):
    """上传文件到data目录"""
    # 检查文件类型
    allowed_types = KnowledgeService.allowed_types()
    ext = file.filename.split('.')[-1].lower() if '.' in file.filename else ''
    if ext not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型，仅支持: {', '.join(allowed_types)}"
        )
    data_path = KnowledgeService.get_data_path(base_id)
    # 确保目录存在
    os.makedirs(data_path, exist_ok=True)
    # 保存文件
    filename = Path(file.filename or "").name
    if filename != file.filename or filename in {"", ".", ".."}:
        raise HTTPException(status_code=400, detail="文件名无效")
    filepath = os.path.join(data_path, filename)

    try:
        await file.seek(0)
        await asyncio.to_thread(KnowledgeService.copy_upload_to_path, file.file, filepath)

        # 获取文件信息
        stat, md5 = await asyncio.gather(
            asyncio.to_thread(os.stat, filepath),
            asyncio.to_thread(get_file_md5_hex, filepath),
        )
        md5 = md5 or ""

        return ResponseModel(
            code=200,
            message="上传成功",
            data={
                "file": {
                    "name": filename,
                    "size": stat.st_size,
                    "md5": md5,
                    "is_vectorized": False
                }
            }
        )
    except Exception as e:  # noqa: BLE001 - HTTP 边界统一转换为 500 响应
        raise HTTPException(status_code=500, detail=f"上传失败: {e!s}")


@router.delete("/files/{filename}", response_model=ResponseModel, summary="删除知识库文件")
async def delete_knowledge_file(
        filename: str,
        base_id: str = Depends(valid_base),
        current_user: User = Depends(get_current_superuser)
):
    """删除指定的知识库文件，同时删除对应的向量数据和MD5记录"""
    data_path = KnowledgeService.get_data_path(base_id)
    if filename != Path(filename).name or filename in {"", ".", ".."}:
        raise HTTPException(status_code=400, detail="文件名无效")
    filepath = os.path.join(data_path, filename)

    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="文件不存在")

    try:
        deleted_vectors = await asyncio.to_thread(KnowledgeService.delete_file_sync, filepath, base_id)

        from windseek.services.chat_service import ChatService
        ChatService.invalidate_rag_cache(base_id)

        return ResponseModel(
            code=200,
            message="删除成功",
            data={"deleted_vectors": deleted_vectors}
        )
    except Exception as e:  # noqa: BLE001 - HTTP 边界统一转换为 500 响应
        raise HTTPException(status_code=500, detail=f"删除失败: {e!s}")


@router.post("/vectorize", response_model=ResponseModel, summary="向量化知识库")
async def vectorize_knowledge(base_id: str = Depends(valid_base), current_user: User = Depends(get_current_superuser)):
    """执行知识库向量化"""
    try:
        from windseek.rag.vector_store import VectorStoreService

        # 创建向量存储服务并加载文档，放到工作线程避免阻塞事件循环
        vs = VectorStoreService(base_id)
        await asyncio.to_thread(vs.load_document)

        from windseek.services.chat_service import ChatService
        ChatService.invalidate_rag_cache(base_id)

        # 获取更新后的统计
        vectorized_md5_list = await asyncio.to_thread(KnowledgeService.get_vectorized_md5_list, base_id)

        return ResponseModel(
            code=200,
            message="向量化完成",
            data={"vectorized_count": len(vectorized_md5_list)}
        )
    except Exception as e:  # noqa: BLE001 - HTTP 边界统一转换为 500 响应
        raise HTTPException(status_code=500, detail=f"向量化失败: {e!s}")


@router.get("/stats", response_model=ResponseModel, summary="获取知识库统计")
async def get_knowledge_stats(base_id: str = Depends(valid_base), current_user: User = Depends(get_current_user)):
    """获取知识库统计信息"""
    data_path = KnowledgeService.get_data_path(base_id)
    chroma_path = KnowledgeService.get_chroma_path(base_id)

    allowed_types = KnowledgeService.allowed_types()
    file_count, total_size, vectorized_count, chroma_size = await asyncio.to_thread(
        KnowledgeService.knowledge_stats_sync,
        data_path,
        chroma_path,
        allowed_types,
        base_id,
    )

    return ResponseModel(
        code=200,
        message="success",
        data={
            "file_count": file_count,
            "total_size": total_size,
            "vectorized_count": vectorized_count,
            "chroma_size": chroma_size,
        }
    )


@router.post("/optimize", response_model=ResponseModel, summary="优化向量数据库")
async def optimize_vector_db(base_id: str = Depends(valid_base), current_user: User = Depends(get_current_superuser)):
    """优化向量数据库，压缩释放空间"""
    try:
        chroma_path = KnowledgeService.get_chroma_path(base_id)
        new_size = await asyncio.to_thread(KnowledgeService.optimize_vector_db_sync, chroma_path)
        if new_size is not None:
            return ResponseModel(
                code=200,
                message="优化完成",
                data={"new_size": new_size}
            )
        return ResponseModel(code=200, message="数据库文件不存在", data=None)
    except Exception as e:  # noqa: BLE001 - HTTP 边界统一转换为 500 响应
        raise HTTPException(status_code=500, detail=f"优化失败: {e!s}")
