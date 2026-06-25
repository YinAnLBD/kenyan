"""
问答Agent - RAG + 多轮对话 + 同行评审
"""
from typing import Dict
from app.agents.base import BaseAgent
from app.agents.bus import MessageBus, MsgType, AgentMessage
from app.services.qa_service import QAService


class QAAgent(BaseAgent):
    """问答Agent"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("QAAgent", bus, paper_id)
        self.qa_service = QAService()
        self.capabilities = ["question_answering", "retrieval", "review_support"]

    def run(self, question: str, **kwargs) -> Dict:
        self.log_event("question", {"question": question[:200]})

        # 检查是否有委托任务
        for msg in self.read_inbox():
            if msg.msg_type == MsgType.DELEGATE and msg.payload.get("task") == "review_extraction":
                result = self._review_extraction(msg.payload)
                return {"type": "delegate_response", "result": result}

        return self.qa_service.ask(question)

    def _review_extraction(self, payload: Dict) -> Dict:
        extracted = payload.get("extracted", {})
        issues = []
        for field, content in extracted.items():
            if not content or len(content) < 10:
                issues.append({"field": field, "issue": "内容过短或缺失", "severity": "warning"})
        return {"reviewed": True, "issues": issues, "approved": len(issues) == 0}

    def receive(self, msg: AgentMessage):
        super().receive(msg)
        if msg.msg_type == MsgType.DELEGATE:
            self.log_event("delegate_received", msg.payload)
