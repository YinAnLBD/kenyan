"""
科研文献智能解析与知识服务系统 v5.0
FastAPI应用工厂 - 薄启动文件
分层架构: api → services → agents → repositories → models
"""
import os
import sys

# 确保后端目录在Python路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.core.config import settings
from app.core.database import init_db

# =========================================================================
# 创建FastAPI应用
# =========================================================================
app = FastAPI(
    title="科研文献智能解析与知识服务系统",
    description="支持论文PDF上传、智能解析、RAG问答、多Agent协作与研读报告生成",
    version="5.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================================
# 注册路由
# =========================================================================
from app.api.auth import router as auth_router
from app.api.papers import router as papers_router
from app.api.parsing import router as parsing_router
from app.api.report import router as report_router
from app.api.qa import router as qa_router
from app.api.annotations import router as annotations_router
from app.api.graph import router as graph_router
from app.api.admin import router as admin_router
from app.api.compare import router as compare_router

app.include_router(auth_router)
app.include_router(papers_router)
app.include_router(parsing_router)
app.include_router(report_router)
app.include_router(qa_router)
app.include_router(annotations_router)
app.include_router(graph_router)
app.include_router(admin_router)
app.include_router(compare_router)

# =========================================================================
# 启动事件
# =========================================================================
@app.on_event("startup")
async def startup():
    """启动初始化"""
    try:
        init_db()
        print("[Main] MySQL数据库初始化成功")
    except Exception as e:
        print(f"[Main] MySQL初始化失败（回退JSON）: {e}")

    # 同步 JSON ← MySQL
    try:
        _sync_json_from_mysql()
    except Exception as e:
        print(f"[Main] 同步跳过: {e}")

    print(f"[Main] 系统启动完成 v5.0.0")
    print(f"[Main] API文档: http://localhost:8000/docs")


def _sync_json_from_mysql():
    """启动时同步：用MySQL的数据修复JSON中缺失的parse_result_json/report_json"""
    import json
    from app.repositories.paper_repo import PaperRepository

    json_path = settings.PAPERS_DB_PATH
    if not os.path.exists(json_path):
        return

    try:
        mysql_papers = PaperRepository().find_all()
        if not mysql_papers:
            return
        mysql_map = {p["id"]: p for p in mysql_papers}

        with open(json_path, "r", encoding="utf-8") as f:
            json_papers = json.load(f)

        updated = False
        for p in json_papers:
            mp = mysql_map.get(p["id"])
            if not mp:
                continue
            if mp.get("parse_result_json") and not p.get("parse_result_json"):
                p["parse_result_json"] = mp["parse_result_json"]
                p["report_json"] = mp.get("report_json")
                p["status"] = mp.get("status", p.get("status", "已解析"))
                updated = True
                print(f"[Sync] 从MySQL恢复 {p['id']} 的解析数据")

        if updated:
            from app.repositories.base import BaseRepository
            repo = BaseRepository()
            repo.json_path = json_path
            repo._save_json(json_papers)
            print("[Main] 已从MySQL同步解析数据到JSON")
    except Exception as e:
        print(f"[Main] JSON同步失败（非致命）: {e}")


# =========================================================================
# 根路由
# =========================================================================
@app.get("/")
async def root():
    """返回前端页面"""
    frontend_path = os.path.join(settings.FRONTEND_DIR, "index.html")
    if os.path.exists(frontend_path):
        return FileResponse(frontend_path)
    return JSONResponse({"message": "科研文献智能解析系统 API", "docs": "/docs", "health": "/health"})


@app.get("/login.html")
async def login_page():
    """返回登录页面"""
    login_path = os.path.join(settings.FRONTEND_DIR, "login.html")
    if os.path.exists(login_path):
        return FileResponse(login_path)
    return JSONResponse({"message": "登录页面未找到"}, status_code=404)


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok", "version": "5.0.0"}
