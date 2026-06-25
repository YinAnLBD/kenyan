"""
共享黑板 - Agent间读写公共状态
"""
from typing import Dict, Any, List
from datetime import datetime


class SharedBlackboard:
    """Agent共享工作空间"""

    def __init__(self, paper_id: str):
        self.paper_id = paper_id
        self._data: Dict[str, Any] = {}
        self._history: List[Dict] = []

    def put(self, key: str, value: Any, source: str = "unknown"):
        self._data[key] = value
        self._history.append({
            "action": "put", "key": key, "source": source,
            "timestamp": datetime.now().isoformat(),
        })

    def get(self, key: str, default=None) -> Any:
        return self._data.get(key, default)

    def has(self, key: str) -> bool:
        return key in self._data

    def all(self) -> Dict:
        return dict(self._data)

    def snapshot(self) -> Dict:
        return {
            "paper_id": self.paper_id,
            "data_keys": list(self._data.keys()),
            "history": self._history[-20:],
        }

    def annotate(self, key: str, annotation: str, source: str):
        annotation_key = f"_annotation_{key}"
        if annotation_key not in self._data:
            self._data[annotation_key] = []
        self._data[annotation_key].append({
            "source": source, "annotation": annotation,
            "time": datetime.now().isoformat(),
        })
