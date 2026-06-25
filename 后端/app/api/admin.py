"""
管理员路由 - /admin/*
"""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Depends
from app.models.user import UserUpdateRequest
from app.core.security import hash_password
from app.repositories.user_repo import UserRepository
from app.repositories.paper_repo import PaperRepository
from app.repositories.extracted_repo import ExtractedInfoRepository
from app.repositories.report_repo import ReportRepository
from app.repositories.chunk_repo import ChunkRepository
from app.api.deps import require_admin

router = APIRouter(prefix="/admin", tags=["管理员"])


@router.get("/users")
async def list_users(admin: dict = Depends(require_admin)):
    """获取所有用户列表"""
    users = UserRepository().list_all()
    return {"status": "success", "users": users, "total": len(users)}


@router.put("/users/{user_id}")
async def update_user(user_id: int, request: UserUpdateRequest, admin: dict = Depends(require_admin)):
    """修改用户信息"""
    repo = UserRepository()
    target = repo.get_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target["role"] == "admin" and admin["user_id"] == user_id:
        if request.role and request.role != "admin":
            raise HTTPException(status_code=400, detail="不能取消自己的管理员权限")

    fields = {}
    if request.role is not None:
        fields["role"] = request.role
    if request.email is not None:
        fields["email"] = request.email
    if request.display_name is not None:
        fields["display_name"] = request.display_name
    if request.is_active is not None:
        fields["is_active"] = int(request.is_active)
    if request.password:
        fields["password_hash"] = hash_password(request.password)

    repo.update(user_id, fields)
    return {"status": "success", "message": "用户信息已更新"}


@router.delete("/users/{user_id}")
async def delete_user(user_id: int, admin: dict = Depends(require_admin)):
    """删除用户"""
    repo = UserRepository()
    target = repo.get_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if admin["user_id"] == user_id:
        raise HTTPException(status_code=400, detail="不能删除自己")

    repo.delete(user_id)
    return {"status": "success", "message": f"用户 {target['username']} 已删除"}


@router.get("/data/export")
async def export_data(
    paper_id: Optional[str] = Query(None),
    format: str = Query("json", pattern="^(json|csv)$"),
    admin: dict = Depends(require_admin),
):
    """管理员导出用户数据"""
    if paper_id:
        data = {}
        paper = PaperRepository().find_by_id(paper_id)
        if not paper:
            raise HTTPException(status_code=404, detail="论文不存在")
        data["paper"] = paper
        data["extracted_info"] = ExtractedInfoRepository().find_by_paper_id(paper_id)
        data["report"] = ReportRepository().find_by_paper_id(paper_id)
        chunks = ChunkRepository().find_by_paper(paper_id)
        data["chunks_preview"] = [{"preview": c.get("preview", ""), "section": c.get("section", "")} for c in chunks]
        data["chunks_count"] = len(chunks)
        return {"status": "success", "paper_id": paper_id, "data": data}

    # 导出全部论文统计
    paper_repo = PaperRepository()
    extracted_repo = ExtractedInfoRepository()
    report_repo = ReportRepository()

    papers_info = []
    for p in paper_repo.find_all():
        papers_info.append({
            "id": p["id"],
            "title": p.get("title", ""),
            "status": p.get("status", ""),
            "upload_time": str(p.get("upload_time", "")),
            "file_size": p.get("file_size", 0),
            "has_extracted": extracted_repo.find_by_paper_id(p["id"]) is not None,
            "has_report": report_repo.find_by_paper_id(p["id"]) is not None,
        })

    if format == "csv":
        import io
        from fastapi.responses import Response
        csv_buf = io.StringIO()
        csv_buf.write("id,title,status,upload_time,file_size,has_extracted,has_report\n")
        for p in papers_info:
            csv_buf.write(f'{p["id"]},{p["title"]},{p["status"]},{p["upload_time"]},{p["file_size"]},{p["has_extracted"]},{p["has_report"]}\n')
        return Response(
            content=csv_buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=research_data_export.csv"},
        )

    return {"status": "success", "papers": papers_info, "total_users": UserRepository().count(), "total_papers": len(papers_info)}
