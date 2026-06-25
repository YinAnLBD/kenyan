"""
Agent基类 - 消息收发 + 黑板读写 + 事件日志
"""
from typing import List, Dict, Any, Optional, Callable
from app.agents.bus import MessageBus, AgentMessage, MsgType


class BaseAgent:
    """增强版Agent基类"""

    def __init__(self, name: str, bus: MessageBus = None, paper_id: str = None):
        self.name = name
        self.bus = bus
        self.paper_id = paper_id
        self.blackboard = None  # SharedBlackboard，由Orchestrator注入
        self.inbox: List[AgentMessage] = []
        self.capabilities: List[str] = []
        if bus:
            bus.subscribe(name, self.receive)

    def receive(self, msg: AgentMessage):
        self.inbox.append(msg)

    def send(self, receiver: str, msg_type: MsgType, payload: Dict):
        if self.bus:
            self.bus.send(AgentMessage(
                msg_id="", sender=self.name, receiver=receiver,
                msg_type=msg_type, payload=payload,
            ))

    def broadcast(self, payload: Dict):
        if self.bus:
            self.bus.broadcast(self.name, payload)

    def log_event(self, event_type: str, data: Dict = None):
        try:
            from app.repositories.base import BaseRepository
            from app.core.database import get_conn
            import json
            with get_conn() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO agent_events (paper_id, agent_name, event_type, event_data) VALUES (%s,%s,%s,%s)",
                    (self.paper_id or "", self.name, event_type, json.dumps(data or {}, ensure_ascii=False))
                )
        except Exception:
            pass

    def read_inbox(self) -> List[AgentMessage]:
        msgs = self.inbox[:]
        self.inbox.clear()
        return msgs

    def bb_put(self, key: str, value: Any):
        if self.blackboard:
            self.blackboard.put(key, value, self.name)

    def bb_get(self, key: str, default=None):
        if self.blackboard:
            return self.blackboard.get(key, default)
        return default

    def run(self, **kwargs) -> Any:
        raise NotImplementedError
