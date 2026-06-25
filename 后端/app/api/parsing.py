"""
论文解析路由 - /parse/*
"""
from fastapi import APIRouter, HTTPException
from app.agents.orchestrator import orchestrator
from app.services.paper_service import PaperService

router = APIRouter(prefix="/parse", tags=["论文解析"])


@router.post("/{paper_id}")
async def parse_paper(paper_id: str):
    """触发论文解析（完整流水线：解析→抽取→知识库→报告）"""
    try:
        result = orchestrator.execute_parse_pipeline(paper_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"解析失败: {str(e)}")


@router.get("/{paper_id}/status")
async def get_parse_status(paper_id: str):
    """查询解析状态"""
    paper = PaperService().get_paper(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="论文不存在")
    return {
        "paper_id": paper_id,
        "status": paper.get("status", "未知"),
        "total_pages": paper.get("total_pages"),
    }


@router.get("/{paper_id}/events")
async def get_parse_events(paper_id: str):
    """获取解析过程中的Agent事件"""
    return {"events": orchestrator.get_events(paper_id)}
