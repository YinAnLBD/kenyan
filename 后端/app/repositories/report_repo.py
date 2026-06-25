"""研读报告数据访问"""
from typing import Optional, Dict
from app.repositories.base import BaseRepository
from app.core.config import settings


class ReportRepository(BaseRepository):
    json_path = settings.PAPERS_DB_PATH
    mysql_table = "reports"
    mysql_primary_key = "paper_id"

    def find_by_paper_id(self, paper_id: str) -> Optional[Dict]:
        """按paper_id查报告"""
        result = self.find_by_id(paper_id)
        if result:
            return result

        # JSON兜底
        papers = self._load_json()
        for p in papers:
            if p.get("id") == paper_id:
                report = p.get("report_json") or p.get("report")
                if report:
                    if isinstance(report, dict):
                        return {"paper_id": paper_id, "report_json": report}
                    return {"paper_id": paper_id, "report_json": {"raw": report}}
        return None

    def save(self, paper_id: str, report: Dict):
        """保存研读报告"""
        entity = {
            "paper_id": paper_id,
            "report_json": report,
            "version": report.get("version", "5.0"),
        }
        try:
            existing = self.find_by_id(paper_id)
            if existing:
                self.update(paper_id, entity)
            else:
                self.insert(entity)
        except Exception:
            pass
        # JSON兜底
        self._json_save_report(paper_id, report)

    def _json_save_report(self, paper_id: str, report: Dict):
        """在papers_db.json中保存report"""
        papers = self._load_json()
        for p in papers:
            if p.get("id") == paper_id:
                p["report_json"] = report
                break
        self._save_json(papers)
