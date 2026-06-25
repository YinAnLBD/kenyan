"""
批注/书签/进度/笔记路由 - /documents/{id}/annotations 等
"""
import json
from fastapi import APIRouter, HTTPException
from app.models.paper import (
    AnnotationRequest, BookmarkRequest,
    ReadingProgressRequest, LearningNoteRequest,
)
from app.core.database import get_conn

router = APIRouter(tags=["标注与笔记"])


# ---- 批注 ----
@router.get("/documents/{paper_id}/annotations")
async def get_annotations(paper_id: str):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM annotations WHERE paper_id = %s ORDER BY page_num", (paper_id,))
        rows = cursor.fetchall()
        return [{"id": r["id"], "page_num": r["page_num"], "text": r.get("text", ""),
                 "highlight": r.get("highlight", ""), "color": r.get("color", "#ffeb3b"),
                 "note": r.get("note", ""),
                 "bbox": json.loads(r["bbox_json"]) if r.get("bbox_json") else None}
                for r in rows]


@router.post("/documents/{paper_id}/annotations")
async def add_annotation(paper_id: str, request: AnnotationRequest):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO annotations (paper_id, page_num, text, highlight, color, bbox_json, note) VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (paper_id, request.page_num, request.text, request.highlight, request.color,
             json.dumps(request.bbox) if request.bbox else None, request.note)
        )
        return {"status": "success", "id": cursor.lastrowid}


@router.delete("/documents/{paper_id}/annotations/{annotation_id}")
async def delete_annotation(paper_id: str, annotation_id: int):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM annotations WHERE id = %s AND paper_id = %s", (annotation_id, paper_id))
        return {"status": "success"}


# ---- 书签 ----
@router.get("/documents/{paper_id}/bookmarks")
async def get_bookmarks(paper_id: str):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM bookmarks WHERE paper_id = %s ORDER BY page_num", (paper_id,))
        return cursor.fetchall()


@router.post("/documents/{paper_id}/bookmarks")
async def add_bookmark(paper_id: str, request: BookmarkRequest):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO bookmarks (paper_id, page_num, title, note) VALUES (%s,%s,%s,%s)",
            (paper_id, request.page_num, request.title, request.note)
        )
        return {"status": "success", "id": cursor.lastrowid}


@router.delete("/documents/{paper_id}/bookmarks/{bookmark_id}")
async def delete_bookmark(paper_id: str, bookmark_id: int):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM bookmarks WHERE id = %s AND paper_id = %s", (bookmark_id, paper_id))
        return {"status": "success"}


# ---- 阅读进度 ----
@router.get("/documents/{paper_id}/progress")
async def get_reading_progress(paper_id: str):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reading_progress WHERE paper_id = %s", (paper_id,))
        row = cursor.fetchone()
        return row or {"paper_id": paper_id, "current_page": 0, "total_pages": 0, "scroll_position": 0}


@router.put("/documents/{paper_id}/progress")
async def update_reading_progress(paper_id: str, request: ReadingProgressRequest):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO reading_progress (paper_id, current_page, total_pages, scroll_position)
               VALUES (%s,%s,%s,%s)
               ON DUPLICATE KEY UPDATE current_page=VALUES(current_page), total_pages=VALUES(total_pages), scroll_position=VALUES(scroll_position)""",
            (paper_id, request.current_page, request.total_pages, request.scroll_position)
        )
        return {"status": "success"}


# ---- 学习笔记 ----
@router.get("/documents/{paper_id}/notes")
async def get_learning_notes(paper_id: str):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM learning_notes WHERE paper_id = %s ORDER BY created_at DESC", (paper_id,))
        rows = cursor.fetchall()
        for r in rows:
            r["tags"] = json.loads(r.get("tags_json", "[]")) if r.get("tags_json") else []
        return rows


@router.post("/documents/{paper_id}/notes")
async def add_learning_note(paper_id: str, request: LearningNoteRequest):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO learning_notes (paper_id, page_num, content, tags_json) VALUES (%s,%s,%s,%s)",
            (paper_id, request.page_num, request.content, json.dumps(request.tags, ensure_ascii=False))
        )
        return {"status": "success", "id": cursor.lastrowid}


@router.delete("/documents/{paper_id}/notes/{note_id}")
async def delete_learning_note(paper_id: str, note_id: int):
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM learning_notes WHERE id = %s AND paper_id = %s", (note_id, paper_id))
        return {"status": "success"}
