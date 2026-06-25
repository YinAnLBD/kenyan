"""论文数据访问 - MySQL+JSON双写"""
import json
from typing import List, Dict, Optional
from app.repositories.base import BaseRepository
from app.core.config import settings


class PaperRepository(BaseRepository):
    json_path = settings.PAPERS_DB_PATH
    mysql_table = "papers"
    mysql_primary_key = "id"

    def find_all(self) -> List[Dict]:
        """MySQL优先 + JSON合并（JSON中可能有不完全同步的）"""
        mysql_papers = []
        json_papers = []
        mysql_ok = False

        try:
            mysql_papers = super().find_all()
            mysql_ok = True
        except Exception:
            pass

        json_papers = self._load_json()

        if mysql_ok:
            mysql_ids = {p["id"] for p in mysql_papers}
            for p in json_papers:
                if p["id"] not in mysql_ids:
                    mysql_papers.append(p)
            return mysql_papers
        return json_papers

    def find_by_filename(self, filename: str) -> Optional[Dict]:
        """按文件名查找"""
        papers = self.find_all()
        for p in papers:
            if p.get("filename") == filename or p.get("original_filename") == filename:
                return p
        return None

    def insert(self, entity: Dict):
        """插入论文（特殊处理tags为JSON字段）"""
        super().insert(entity)

    def _serialize_val(self, val) -> any:
        if isinstance(val, (list, dict)):
            return json.dumps(val, ensure_ascii=False)
        if isinstance(val, bool):
            return int(val)
        return super()._serialize_val(val)
