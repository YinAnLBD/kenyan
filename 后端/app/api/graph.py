"""
知识图谱路由 - /graph/*
"""
from fastapi import APIRouter, HTTPException
from app.services.graph_service import GraphService

router = APIRouter(prefix="/graph", tags=["知识图谱"])


@router.get("")
async def get_graph():
    """获取完整知识图谱"""
    return GraphService().get_graph()


@router.get("/entity/{name}")
async def get_entity(name: str):
    """获取单个实体详情"""
    entity = GraphService().get_entity(name)
    if not entity:
        raise HTTPException(status_code=404, detail="实体不存在")
    return entity


@router.get("/type/{entity_type}")
async def get_by_type(entity_type: str):
    """按类型获取实体"""
    return GraphService().get_by_type(entity_type)
