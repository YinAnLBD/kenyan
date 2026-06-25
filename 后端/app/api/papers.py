"""
论文管理路由 - /upload, /documents/*
"""
import os
import uuid
from datetime import datetime
from fastapi import APIRouter, File, UploadFile, HTTPException
from fastapi.responses import FileResponse

from app.models.paper import TagsRequest, NoteRequest, FavoriteRequest
from app.services.paper_service import PaperService
from app.core.config import settings

router = APIRouter(tags=["论文管理"])


@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """上传PDF论文"""
    service = PaperService()
    try:
        paper_id = await service.upload(file)
        return {
            "status": "success",
            "paper_id": paper_id,
            "filename": file.filename,
            "message": "上传成功！正在等待解析...",
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/documents")
async def get_documents():
    """获取文献列表"""
    return PaperService().list_papers()


@router.get("/documents/{paper_id}")
async def get_document_detail(paper_id: str):
    """获取单篇论文详情"""
    paper = PaperService().get_paper(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="论文不存在")
    return paper


@router.delete("/documents/{paper_id}")
async def delete_document(paper_id: str):
    """删除论文（MySQL+JSON+文件 三同步）"""
    try:
        PaperService().delete(paper_id)
        return {"status": "success", "message": "删除成功"}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/documents/{paper_id}/tags")
async def update_document_tags(paper_id: str, request: TagsRequest):
    """更新论文标签"""
    try:
        PaperService().update_tags(paper_id, request.tags)
        return {"status": "success", "paper_id": paper_id, "tags": request.tags}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/documents/{paper_id}/favorite")
async def update_document_favorite(paper_id: str, request: FavoriteRequest):
    """更新论文收藏状态"""
    try:
        PaperService().update_favorite(paper_id, request.favorite)
        return {"status": "success", "paper_id": paper_id, "favorite": request.favorite}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/documents/{paper_id}/note")
async def update_document_note(paper_id: str, request: NoteRequest):
    """更新论文笔记"""
    try:
        PaperService().update_note(paper_id, request.note)
        return {"status": "success", "paper_id": paper_id, "note": request.note}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/papers/{paper_id}/pdf")
async def serve_pdf(paper_id: str):
    """在线阅读PDF"""
    service = PaperService()
    paper = service.get_paper(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="论文不存在")

    filename = paper.get("filename", "")
    file_path = os.path.join(settings.UPLOAD_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="PDF文件不存在")

    safe_filename = paper.get("original_filename", filename)
    # 移除不安全字符
    import re
    safe_filename = re.sub(r'[^\w\s.\-()（）]', '_', safe_filename)

    return FileResponse(
        file_path,
        media_type="application/pdf",
        filename=safe_filename,
    )
