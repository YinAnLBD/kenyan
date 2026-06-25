"""
向量检索器 - 封装搜索逻辑
"""
from typing import List, Dict, Optional
from app.vectordb.store import MySQLVectorStore


class VectorRetriever:
    """向量检索引擎"""

    def __init__(self):
        self.store = MySQLVectorStore()

    def search(
        self,
        query: str,
        top_k: int = 5,
        paper_id: Optional[str] = None,
    ) -> List[Dict]:
        """检索相关文档片段"""
        return self.store.search(query, top_k=top_k, paper_id=paper_id)

    def get_stats(self) -> Dict:
        """获取向量库统计信息"""
        from app.repositories.chunk_repo import ChunkRepository
        return {
            "total_chunks": ChunkRepository().count(),
            "store_type": "MySQL",
        }
