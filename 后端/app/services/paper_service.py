"""
论文服务 - 上传、解析、删除等核心业务流程编排
"""
import os
import uuid
import json
from datetime import datetime
from typing import List, Dict, Optional

from app.core.config import settings
from app.repositories.paper_repo import PaperRepository
from app.repositories.extracted_repo import ExtractedInfoRepository
from app.repositories.report_repo import ReportRepository
from app.repositories.chunk_repo import ChunkRepository

from parsers.pdf_parser import PDFParser


class PaperService:
    """论文业务逻辑编排"""

    def __init__(self):
        self.paper_repo = PaperRepository()
        self.extracted_repo = ExtractedInfoRepository()
        self.report_repo = ReportRepository()
        self.chunk_repo = ChunkRepository()
        self.parser = PDFParser()

    # ---- 上传 ----
    async def upload(self, file) -> str:
        """上传PDF论文"""
        if not file.filename.endswith('.pdf'):
            raise ValueError("只能上传 PDF 文件！")

        paper_id = str(uuid.uuid4())[:8]
        safe_filename = f"{paper_id}_{file.filename}"

        file_path = os.path.join(settings.UPLOAD_DIR, safe_filename)
        content = await file.read()
        with open(file_path, "wb") as buffer:
            buffer.write(content)

        paper_entry = {
            "id": paper_id,
            "title": file.filename.replace(".pdf", ""),
            "filename": safe_filename,
            "original_filename": file.filename,
            "status": "待解析",
            "upload_time": datetime.now().isoformat(),
            "file_size": len(content),
            "tags": [],
            "total_pages": None,
            "favorite": False,
            "note": "",
        }

        self.paper_repo.insert(paper_entry)
        return paper_id

    # ---- 查询 ----
    def list_papers(self) -> List[Dict]:
        """获取论文列表"""
        papers = self.paper_repo.find_all()
        return [
            {
                "id": p["id"],
                "title": p.get("title", ""),
                "filename": p.get("original_filename", p.get("filename", "")),
                "status": p.get("status", "待解析"),
                "upload_time": str(p.get("upload_time", "")),
                "file_size": p.get("file_size", 0),
                "tags": p.get("tags", []),
                "total_pages": p.get("total_pages"),
                "favorite": p.get("favorite", False),
                "note": p.get("note", ""),
            }
            for p in reversed(papers)
        ]

    def get_paper(self, paper_id: str) -> Optional[Dict]:
        """获取单篇论文详情"""
        return self.paper_repo.find_by_id(paper_id)

    # ---- 解析 ----
    def parse(self, paper_id: str) -> Dict:
        """解析论文"""
        paper = self.paper_repo.find_by_id(paper_id)
        if not paper:
            raise FileNotFoundError(f"论文不存在: {paper_id}")

        file_path = os.path.join(settings.UPLOAD_DIR, paper.get("filename", ""))
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # PDF解析
        result = self.parser.parse(file_path)
        metadata = self.parser.extract_metadata(result.get("full_text", ""))
        result["metadata"] = metadata

        # 更新paper状态
        self.paper_repo.update(paper_id, {
            "status": "已解析",
            "total_pages": result.get("total_pages"),
            "parse_result_json": result,
        })

        return {
            "paper_id": paper_id,
            "title": metadata.get("title", ""),
            "authors": metadata.get("authors", ""),
            "total_pages": result.get("total_pages", 0),
            "sections": len(result.get("sections", [])),
            "references": len(result.get("references", [])),
            "figures": len(result.get("figures", [])),
            "tables": len(result.get("tables", [])),
        }

    # ---- 删除 ----
    def delete(self, paper_id: str) -> bool:
        """删除论文（MySQL+JSON+文件三同步）"""
        paper = self.paper_repo.find_by_id(paper_id)
        if not paper:
            # JSON兜底
            papers = self.paper_repo._load_json()
            for p in papers:
                if p.get("id") == paper_id:
                    paper = p
                    break
        if not paper:
            raise FileNotFoundError(f"论文不存在: {paper_id}")

        filename = paper.get("filename", "")

        # 1. 先删JSON（防止合并逻辑复活）
        self.paper_repo._json_delete(paper_id)

        # 2. 删MySQL
        mysql_deleted = self.paper_repo.delete(paper_id)

        # 3. 验证JSON已删除
        remaining = self.paper_repo._load_json()
        if any(p.get("id") == paper_id for p in remaining):
            raise RuntimeError("删除失败，请重试")

        # 4. 清理文件
        if filename:
            for fpath in [os.path.join(settings.UPLOAD_DIR, filename)]:
                try:
                    if os.path.exists(fpath):
                        os.remove(fpath)
                except Exception:
                    pass

        # 5. 清理chunks和KG
        try:
            self.chunk_repo.delete_by_paper(paper_id)
        except Exception:
            pass

        return True

    # ---- 标签/收藏/笔记 ----
    def update_tags(self, paper_id: str, tags: List[str]):
        paper = self.get_paper(paper_id)
        if not paper:
            raise FileNotFoundError(f"论文不存在: {paper_id}")
        self.paper_repo.update(paper_id, {"tags": tags})

    def update_favorite(self, paper_id: str, favorite: bool):
        paper = self.get_paper(paper_id)
        if not paper:
            raise FileNotFoundError(f"论文不存在: {paper_id}")
        self.paper_repo.update(paper_id, {"favorite": int(favorite)})

    def update_note(self, paper_id: str, note: str):
        paper = self.get_paper(paper_id)
        if not paper:
            raise FileNotFoundError(f"论文不存在: {paper_id}")
        self.paper_repo.update(paper_id, {"note": note})
