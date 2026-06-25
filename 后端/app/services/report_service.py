"""
研读报告服务 - 报告生成、结构化、导出
"""
from datetime import datetime
from typing import Dict, Optional, List

from app.repositories.report_repo import ReportRepository
from app.repositories.extracted_repo import ExtractedInfoRepository
from app.repositories.paper_repo import PaperRepository
from app.llm.client import LLMClient


class ReportService:
    """报告业务逻辑"""

    def __init__(self):
        self.report_repo = ReportRepository()
        self.extracted_repo = ExtractedInfoRepository()
        self.paper_repo = PaperRepository()
        self.llm = LLMClient()

    def get_report(self, paper_id: str) -> Optional[Dict]:
        """获取报告（自动生成content文本、降级兜底）"""
        # 1. 查报告数据
        report_obj = self._load_report_data(paper_id)
        extracted_info = self._load_extracted_data(paper_id)

        if not report_obj and not extracted_info:
            # 尝试自动生成
            paper = self.paper_repo.find_by_id(paper_id)
            if not paper:
                return None
            if not paper.get("parse_result_json"):
                return self._build_fallback_report(paper)
            report_obj = self._auto_generate_report(paper_id, paper)

        # 2. 确保content字段存在
        if report_obj and "content" not in report_obj:
            report_obj["content"] = self._structured_report_to_text(report_obj)

        if not report_obj:
            report_obj = {
                "basic_info": {"title": "未解析"},
                "profile": {"total_score": 0},
                "structured_fields": [],
                "content": "该论文尚未生成研读报告，请先解析论文。",
            }

        return {
            "report": report_obj,  # 老前端读这个
            "report_json": report_obj,  # 新前端读这个
            "extracted": extracted_info or {},
        }

    def _load_report_data(self, paper_id: str) -> Optional[Dict]:
        """加载报告数据（MySQL优先+JSON兜底）"""
        row = self.report_repo.find_by_paper_id(paper_id)
        if row:
            rj = row.get("report_json")
            if isinstance(rj, dict):
                return rj
            if isinstance(rj, str):
                import json
                try:
                    return json.loads(rj)
                except Exception:
                    pass
        return None

    def _load_extracted_data(self, paper_id: str) -> Optional[Dict]:
        """加载信息抽取数据"""
        row = self.extracted_repo.find_by_paper_id(paper_id)
        if row:
            return {
                "research_background": row.get("research_background", ""),
                "research_question": row.get("research_question", ""),
                "method": row.get("method", ""),
                "experiment": row.get("experiment", ""),
                "result": row.get("result", ""),
                "innovation": row.get("innovation", ""),
                "limitation": row.get("limitation", ""),
            }
        return None

    def _build_fallback_report(self, paper: Dict) -> Dict:
        """构建降级报告（JSON兜底无数据时）"""
        return {
            "report": {
                "basic_info": {
                    "title": paper.get("title", "未知标题"),
                    "authors": "未知",
                    "keywords": "无",
                },
                "profile": {"total_score": 0},
                "structured_fields": [],
                "content": "该论文数据不完整，建议重新解析。",
            },
            "report_json": {
                "basic_info": {
                    "title": paper.get("title", "未知标题"),
                    "authors": "未知",
                },
                "profile": {"total_score": 0},
                "structured_fields": [],
                "content": "该论文数据不完整，建议重新解析。",
            },
            "extracted": {},
        }

    def _auto_generate_report(self, paper_id: str, paper: Dict) -> Dict:
        """自动生成报告"""
        parse_result = paper.get("parse_result_json", {})
        if isinstance(parse_result, str):
            import json
            try:
                parse_result = json.loads(parse_result)
            except Exception:
                parse_result = {}

        metadata = parse_result.get("metadata", {})
        basic_info = {
            "title": metadata.get("title", paper.get("title", "未知标题")),
            "authors": metadata.get("authors", "未知"),
            "keywords": metadata.get("keywords", "无"),
            "doi": metadata.get("doi", ""),
            "year": metadata.get("year", ""),
            "journal": metadata.get("journal", ""),
            "abstract": metadata.get("abstract", ""),
            "total_pages": parse_result.get("total_pages", 0),
            "sections_count": len(parse_result.get("sections", [])),
            "references_count": len(parse_result.get("references", [])),
            "figures_count": len(parse_result.get("figures", [])),
        }

        report = {
            "basic_info": basic_info,
            "profile": {"total_score": 0},
            "structured_fields": [],
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        report["content"] = self._structured_report_to_text(report)

        # 保存
        try:
            self.report_repo.save(paper_id, report)
        except Exception:
            pass

        return report

    def _structured_report_to_text(self, report: Dict) -> str:
        """结构化报告转可读文本"""
        parts = []
        bi = report.get("basic_info", {})
        parts.append(f"论文标题: {bi.get('title', '未知')}")
        parts.append(f"作者: {bi.get('authors', '未知')}")
        parts.append(f"关键词: {bi.get('keywords', '无')}")
        if bi.get("doi"):
            parts.append(f"DOI: {bi['doi']}")
        parts.append("")
        parts.append(f"总页数: {bi.get('total_pages', 0)}")
        parts.append(f"章节数: {bi.get('sections_count', 0)}")
        parts.append(f"参考文献: {bi.get('references_count', 0)}")
        parts.append(f"图表: {bi.get('figures_count', 0)}/{bi.get('tables_count', 0)}")
        parts.append("")

        abstract = bi.get("abstract", "")
        if abstract:
            parts.append(f"摘要:\n{abstract}\n")

        for field in report.get("structured_fields", []):
            if field.get("has_content"):
                parts.append(f"{field.get('icon', '')} {field.get('label', '')}:")
                parts.append(f"  {field.get('content', '')}")
                parts.append("")

        parts.append(f"\n生成时间: {report.get('generated_at', '未知')}")
        return "\n".join(parts)

    # ---- 导出 ----
    def export_report(self, paper_id: str, format: str = "txt") -> Optional[str]:
        """导出报告为文本"""
        report = self.get_report(paper_id)
        if not report:
            return None

        report_obj = report.get("report_json") or report.get("report", {})
        content = report_obj.get("content", "") if isinstance(report_obj, dict) else str(report_obj)

        if format == "txt":
            return content
        elif format == "json":
            import json
            return json.dumps(report, ensure_ascii=False, indent=2)
        return content

    def export_docx(self, paper_id: str) -> Optional[str]:
        """导出为DOCX（返回文件路径）"""
        content = self.export_report(paper_id, "txt")
        if not content:
            return None

        import os
        out_path = os.path.join(settings.EXPORT_DIR, f"{paper_id}_report.docx")
        try:
            from docx import Document
            doc = Document()
            doc.add_heading("研读报告", 0)
            for para in content.split('\n'):
                if para.strip():
                    doc.add_paragraph(para)
            doc.save(out_path)
            return out_path
        except ImportError:
            # 回退为txt
            txt_path = os.path.join(settings.EXPORT_DIR, f"{paper_id}_report.txt")
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(content)
            return txt_path
