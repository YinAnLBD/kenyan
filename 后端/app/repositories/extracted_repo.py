"""信息抽取数据访问"""
from typing import Optional, Dict
from app.repositories.base import BaseRepository
from app.core.config import settings


class ExtractedInfoRepository(BaseRepository):
    json_path = settings.PAPERS_DB_PATH  # 复用papers_db.json中的extracted_info
    mysql_table = "extracted_info"
    mysql_primary_key = "paper_id"

    def find_by_paper_id(self, paper_id: str) -> Optional[Dict]:
        """按paper_id查询（查paper list中的extracted_info字段）"""
        # 先查MySQL
        result = self.find_by_id(paper_id)
        if result:
            return result

        # JSON兜底（从papers_db.json的paper记录中提取）
        papers = self._load_json()
        for p in papers:
            if p.get("id") == paper_id:
                extracted = p.get("extracted_info")
                if extracted:
                    return extracted
        return None

    def save(self, paper_id: str, extracted: Dict):
        """保存信息抽取结果"""
        entity = {
            "paper_id": paper_id,
            "research_background": extracted.get("research_background", ""),
            "research_question": extracted.get("research_question", ""),
            "method": extracted.get("method", ""),
            "experiment": extracted.get("experiment", ""),
            "result": extracted.get("result", ""),
            "innovation": extracted.get("innovation", ""),
            "limitation": extracted.get("limitation", ""),
            "raw_json": extracted,
        }
        # MySQL
        try:
            existing = self.find_by_id(paper_id)
            if existing:
                self.update(paper_id, entity)
            else:
                self.insert(entity)
        except Exception:
            pass
        # JSON兜底
        self._json_save_extracted(paper_id, extracted)

    def _json_save_extracted(self, paper_id: str, extracted: Dict):
        """在papers_db.json中保存extracted_info"""
        papers = self._load_json()
        for p in papers:
            if p.get("id") == paper_id:
                p["extracted_info"] = extracted
                break
        self._save_json(papers)
