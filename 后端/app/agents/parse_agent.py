"""
论文解析Agent - PDF → 结构化文本
"""
import os
from typing import Dict, List
from app.agents.base import BaseAgent
from app.agents.bus import MessageBus
from parsers.pdf_parser import PDFParser


class PaperParseAgent(BaseAgent):
    """论文解析Agent"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("ParseAgent", bus, paper_id)
        self.parser = PDFParser()
        self.capabilities = ["pdf_parsing", "metadata_extraction", "section_detection"]

    def run(self, file_path: str, **kwargs) -> Dict:
        self.log_event("start", {"file": os.path.basename(file_path)})
        result = self.parser.parse(file_path)
        metadata = self.parser.extract_metadata(result.get("full_text", ""))
        result["metadata"] = metadata

        self.bb_put("parse_result", result)
        self.bb_put("full_text", result.get("full_text", ""))
        self.bb_put("metadata", metadata)
        self.bb_put("sections", result.get("sections", []))
        self.bb_put("total_pages", result.get("total_pages", 0))

        self.broadcast({"event": "parse_complete", "total_pages": result.get("total_pages")})
        self.log_event("complete", {"total_pages": result.get("total_pages")})
        return result
