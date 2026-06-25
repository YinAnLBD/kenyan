"""
信息抽取Agent - LLM+规则双引擎 + 同行评审
"""
import os
import re
from typing import Dict, List, Optional
from app.agents.base import BaseAgent
from app.agents.bus import MessageBus, MsgType
from app.llm.client import LLMClient


class InfoExtractionAgent(BaseAgent):
    """信息抽取Agent"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("ExtractAgent", bus, paper_id)
        self.llm = LLMClient()
        self.capabilities = ["info_extraction", "keyword_extraction", "quality_estimation"]

    def run(self, text: str = None, metadata: Dict = None, sections: List[Dict] = None, **kwargs) -> Dict:
        text = text or self.bb_get("full_text", "")
        metadata = metadata or self.bb_get("metadata", {})
        sections = sections or self.bb_get("sections", [])

        self.log_event("start", {"text_len": len(text)})

        # 1. LLM提取
        title = (metadata or {}).get("title", "未知")
        llm_result = self.llm.extract(text, title=title)

        if llm_result and any(v for v in llm_result.values()):
            extracted = llm_result
            self.log_event("llm_extracted", {"fields": list(extracted.keys())})
        else:
            # 2. 回退规则提取
            extracted = self._rule_extract(text, sections)
            self.log_event("rule_fallback", {"fields": list(extracted.keys())})

        # 3. 质量评估
        quality_score = self._assess_quality(extracted)
        extracted["_quality_score"] = quality_score
        self.bb_put("extracted_info", extracted)

        # 4. 低质量时请求同行评审
        if quality_score < 40:
            self.send("QAAgent", MsgType.DELEGATE, {
                "task": "review_extraction",
                "extracted": {k: v[:100] for k, v in extracted.items() if k[0] != "_"},
                "suggestion": "low_quality_extraction",
            })

        self.broadcast({"event": "extraction_complete", "quality": quality_score})
        self.log_event("complete", {"quality": quality_score})
        return extracted

    def _rule_extract(self, text: str, sections: List[Dict]) -> Dict:
        field_configs = [
            ("research_background", ["introduction", "background", "related work", "引言", "背景", "相关工作"]),
            ("research_question", ["problem", "challenge", "objective", "问题", "挑战", "目标"]),
            ("method", ["method", "approach", "proposed", "model", "framework", "方法", "模型"]),
            ("experiment", ["experiment", "evaluation", "dataset", "实验", "评估"]),
            ("result", ["result", "performance", "accuracy", "结果", "指标"]),
            ("innovation", ["contribution", "novel", "innovation", "创新", "贡献"]),
            ("limitation", ["limitation", "future work", "conclusion", "局限", "未来"]),
        ]
        extracted = {}
        for key, keywords in field_configs:
            extracted[key] = self._extract_by_section(text, sections, keywords)
        return extracted

    def _extract_by_section(self, text: str, sections: List[Dict], keywords: List[str], max_chars: int = 800) -> str:
        if sections:
            for sec in sections:
                sec_lower = sec["title"].lower()
                if any(kw.lower() in sec_lower for kw in keywords):
                    start = sec.get("char_offset", 0)
                    end = min(start + 3000, len(text))
                    for s2 in sections:
                        if s2.get("char_offset", 0) > start + 10:
                            end = min(end, s2["char_offset"])
                            break
                    return text[start:end].strip()[:max_chars]
        paragraphs = text.split('\n\n')
        for para in paragraphs:
            para_lower = para.lower()
            if any(kw.lower() in para_lower for kw in keywords):
                return para.strip()[:max_chars]
        return ""

    def _assess_quality(self, extracted: Dict) -> int:
        fields = ["research_background", "research_question", "method", "experiment", "result", "innovation", "limitation"]
        filled = sum(1 for f in fields if extracted.get(f) and len(extracted.get(f, "")) > 20)
        return int(filled / len(fields) * 100)
