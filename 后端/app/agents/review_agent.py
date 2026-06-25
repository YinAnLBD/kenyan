"""
报告生成Agent - 结构化报告 + AI建议
"""
from datetime import datetime
from typing import Dict
from app.agents.base import BaseAgent
from app.agents.bus import MessageBus


class ReportAgent(BaseAgent):
    """报告生成Agent"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("ReportAgent", bus, paper_id)
        self.capabilities = ["report_generation", "scoring", "suggestion"]

    def run(self, paper_info: Dict = None, extracted_info: Dict = None, **kwargs) -> Dict:
        paper_info = paper_info or self.bb_get("parse_result", {})
        extracted_info = extracted_info or self.bb_get("extracted_info", {})

        self.log_event("start", {})

        report = self._generate_structured_report(paper_info, extracted_info)
        report["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")

        # 存入MySQL
        try:
            from app.repositories.report_repo import ReportRepository
            ReportRepository().save(self.paper_id or "", report)
            self.log_event("saved_to_mysql", {})
        except Exception:
            pass

        self.bb_put("report", report)
        self.broadcast({"event": "report_generated", "total_score": report.get("profile", {}).get("total_score", 0)})

        return {"report": report}

    def _generate_structured_report(self, paper_info: Dict, extracted: Dict = None) -> Dict:
        meta = paper_info.get("metadata", {})
        extracted = extracted or {}

        basic_info = {
            "title": meta.get("title", "未知标题"),
            "authors": meta.get("authors", "未知"),
            "keywords": meta.get("keywords", "无"),
            "doi": meta.get("doi", ""),
            "year": meta.get("year", ""),
            "journal": meta.get("journal", ""),
            "abstract": meta.get("abstract", ""),
            "total_pages": paper_info.get("total_pages", 0),
            "sections_count": len(paper_info.get("sections", [])),
            "references_count": len(paper_info.get("references", [])),
            "figures_count": len(paper_info.get("figures", [])),
            "tables_count": len(paper_info.get("tables", [])),
        }

        structured_fields = []
        field_map = [
            ("research_background", "研究背景", "\U0001F52C", "该研究的背景与动机"),
            ("research_question", "研究问题", "\u2753", "论文要解决的核心问题"),
            ("method", "方法流程", "\u2699\uFE0F", "提出的方法与技术路线"),
            ("experiment", "实验设计", "\U0001F9EA", "实验设置与评价方案"),
            ("result", "主要结果", "\U0001F4CA", "关键实验发现"),
            ("innovation", "创新点", "\U0001F4A1", "论文主要贡献与创新"),
            ("limitation", "局限性", "\u26A0\uFE0F", "不足与未来方向"),
        ]
        for key, label, icon, desc in field_map:
            val = extracted.get(key, "")
            if val:
                structured_fields.append({
                    "key": key, "label": label, "icon": icon,
                    "description": desc, "content": val, "has_content": True,
                })

        profile = self._compute_profile(extracted, meta, paper_info)

        # 生成文本内容
        content = self._structured_report_to_text({
            "basic_info": basic_info,
            "profile": profile,
            "structured_fields": structured_fields,
        })

        return {
            "basic_info": basic_info,
            "profile": profile,
            "structured_fields": structured_fields,
            "content": content,
        }

    def _compute_profile(self, extracted: Dict, meta: Dict, paper_info: Dict) -> Dict:
        fields = ["research_background", "research_question", "method", "experiment", "result", "innovation", "limitation"]
        filled = sum(1 for f in fields if extracted.get(f) and len(extracted.get(f, "")) > 20)
        total_score = min(100, int(filled / len(fields) * 100))

        return {
            "total_score": total_score,
            "completeness": filled,
            "total_fields": len(fields),
            "has_abstract": bool(meta.get("abstract")),
            "has_references": len(paper_info.get("references", [])) > 0,
        }

    def _structured_report_to_text(self, report: Dict) -> str:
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
        parts.append("")

        abstract = bi.get("abstract", "")
        if abstract:
            parts.append(f"摘要:\n{abstract}\n")

        for field in report.get("structured_fields", []):
            if field.get("has_content"):
                parts.append(f"{field.get('icon', '')} {field.get('label', '')}:")
                parts.append(f"  {field.get('content', '')}")
                parts.append("")
        return "\n".join(parts)
