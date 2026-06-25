"""
研读报告路由 - /report/*
"""
import os
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from app.services.report_service import ReportService
from app.core.config import settings

router = APIRouter(prefix="/report", tags=["研读报告"])


@router.get("/{paper_id}")
async def get_report(paper_id: str):
    """获取研读报告"""
    service = ReportService()
    report = service.get_report(paper_id)
    if not report:
        return JSONResponse(
            content={
                "report": {"basic_info": {"title": "未找到"}, "profile": {}, "structured_fields": [], "content": "未找到该论文的报告数据，请先解析论文。"},
                "report_json": {"basic_info": {"title": "未找到"}, "profile": {}, "structured_fields": [], "content": "未找到该论文的报告数据，请先解析论文。"},
                "extracted": {},
            }
        )
    return report


@router.get("/{paper_id}/export")
async def export_report(paper_id: str, format: str = Query("json")):
    """导出研读报告"""
    service = ReportService()

    if format == "docx":
        out_path = service.export_docx(paper_id)
        if not out_path:
            raise HTTPException(status_code=404, detail="报告不存在")
        return FileResponse(
            out_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=f"{paper_id}_report.docx",
        )

    content = service.export_report(paper_id, format)
    if not content:
        raise HTTPException(status_code=404, detail="报告不存在")

    if format == "txt":
        txt_path = os.path.join(settings.EXPORT_DIR, f"{paper_id}_report.txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(content)
        return FileResponse(
            txt_path,
            media_type="text/plain",
            filename=f"{paper_id}_report.txt",
        )

    return {"paper_id": paper_id, "format": "json", "data": content}
