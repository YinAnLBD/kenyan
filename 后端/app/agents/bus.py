"""
Agent消息总线 - 点对点 + 广播通信
"""
from typing import Dict, List, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import uuid


class MsgType(Enum):
    REQUEST = "request"
    RESPONSE = "response"
    FEEDBACK = "feedback"
    BROADCAST = "broadcast"
    VOTE = "vote"
    DELEGATE = "delegate"
    ALERT = "alert"


@dataclass
class AgentMessage:
    msg_id: str
    sender: str
    receiver: str  # "*" = broadcast
    msg_type: MsgType
    payload: Dict = field(default_factory=dict)
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()
        if not self.msg_id:
            self.msg_id = str(uuid.uuid4())[:8]


class MessageBus:
    """消息总线：Agent间通信中枢"""

    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}
        self.message_log: List[AgentMessage] = []

    def subscribe(self, agent_name: str, callback: Callable):
        if agent_name not in self.subscribers:
            self.subscribers[agent_name] = []
        self.subscribers[agent_name].append(callback)

    def send(self, msg: AgentMessage):
        self.message_log.append(msg)
        receivers = [msg.receiver] if msg.receiver != "*" else list(self.subscribers.keys())
        for name in receivers:
            if name in self.subscribers and name != msg.sender:
                for cb in self.subscribers[name]:
                    try:
                        cb(msg)
                    except Exception as e:
                        print(f"[MessageBus] 投递失败 {name}: {e}")

    def broadcast(self, sender: str, payload: Dict):
        self.send(AgentMessage(
            msg_id="", sender=sender, receiver="*",
            msg_type=MsgType.BROADCAST, payload=payload,
        ))

    def get_history(self, limit: int = 100) -> List[Dict]:
        return [
            {"msg_id": m.msg_id, "sender": m.sender, "receiver": m.receiver,
             "type": m.msg_type.value, "payload": m.payload, "time": m.timestamp}
            for m in self.message_log[-limit:]
        ]
