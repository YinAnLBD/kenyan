"""
动态编排器 - 多Agent工作流编排
"""
import os
from typing import Dict, Optional
from app.agents.bus import MessageBus
from app.agents.blackboard import SharedBlackboard
from app.agents.parse_agent import PaperParseAgent
from app.agents.extract_agent import InfoExtractionAgent
from app.agents.qa_agent import QAAgent
from app.agents.summary_agent import KnowledgeBaseAgent
from app.agents.review_agent import ReportAgent
from app.repositories.paper_repo import PaperRepository
from app.repositories.extracted_repo import ExtractedInfoRepository
from app.core.config import settings


class Orchestrator:
    """多Agent工作流编排器"""

    def __init__(self):
        self.bus = MessageBus()

    def execute_parse_pipeline(self, paper_id: str) -> Dict:
        """执行完整的解析流水线：解析→抽取→知识库→报告"""
        paper_repo = PaperRepository()
        paper = paper_repo.find_by_id(paper_id)
        if not paper:
            return {"status": "error", "message": f"论文不存在: {paper_id}"}

        file_path = os.path.join(settings.UPLOAD_DIR, paper.get("filename", ""))
        if not os.path.exists(file_path):
            return {"status": "error", "message": f"文件不存在: {file_path}"}

        blackboard = SharedBlackboard(paper_id)

        # 1. 解析Agent
        parse_agent = PaperParseAgent(self.bus, paper_id)
        parse_agent.blackboard = blackboard
        parse_result = parse_agent.run(file_path)

        # 更新paper状态
        paper_repo.update(paper_id, {
            "status": "已解析",
            "total_pages": parse_result.get("total_pages"),
            "parse_result_json": parse_result,
        })

        # 2. 信息抽取Agent
        extract_agent = InfoExtractionAgent(self.bus, paper_id)
        extract_agent.blackboard = blackboard
        extracted = extract_agent.run()

        # 保存抽取结果
        if extracted:
            try:
                ExtractedInfoRepository().save(paper_id, extracted)
            except Exception:
                pass

        # 3. 知识库构建Agent
        kb_agent = KnowledgeBaseAgent(self.bus, paper_id)
        kb_agent.blackboard = blackboard
        kb_result = kb_agent.run()

        # 4. 报告生成Agent
        report_agent = ReportAgent(self.bus, paper_id)
        report_agent.blackboard = blackboard
        report_result = report_agent.run()

        return {
            "status": "success",
            "paper_id": paper_id,
            "parse": {"total_pages": parse_result.get("total_pages", 0)},
            "extracted_fields": len([v for v in extracted.values() if v]),
            "chunks": kb_result.get("chunks_count", 0),
            "report": report_result.get("report", {}).get("profile", {}),
            "events": self.bus.get_history(20),
        }

    def get_events(self, paper_id: str = None, limit: int = 50) -> list:
        """获取Agent事件历史"""
        events = self.bus.get_history(limit)
        if paper_id:
            events = [e for e in events if e.get("paper_id") == paper_id]
        return events


# 全局单例
orchestrator = Orchestrator()
