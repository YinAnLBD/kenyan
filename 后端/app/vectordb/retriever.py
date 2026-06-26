"""
向量检索器 - 封装 FAISS/暴力搜索 + 阈值过滤 + 分页
"""
from typing import List, Dict, Optional
from app.vectordb.store import MySQLVectorStore


class VectorRetriever:
    """向量检索引擎: 保持向后兼容的 search() 接口"""

    def __init__(self):
        self.store = MySQLVectorStore()

    def search(
        self,
        query: str,
        top_k: int = 5,
        paper_id: Optional[str] = None,
        threshold: float = 0.0,
        offset: int = 0,
    ) -> List[Dict]:
        """
        检索相关文档片段.

        Args:
            query: 查询文本
            top_k: 返回数量上限
            paper_id: 限定论文范围 (None=全局搜索)
            threshold: 相似度阈值 (0~1), 低于此值的结果被过滤, 默认0不过滤
            offset: 分页偏移量

        Returns:
            [{"text", "score", "metadata", "paper_id", "preview"}, ...]
        """
        return self.store.search(
            query,
            top_k=top_k,
            paper_id=paper_id,
            threshold=threshold,
            offset=offset,
        )

    def search_with_stats(
        self,
        query: str,
        top_k: int = 5,
        paper_id: Optional[str] = None,
        threshold: float = 0.0,
        offset: int = 0,
    ) -> Dict:
        """带统计信息的检索"""
        return self.store.search_with_stats(
            query,
            top_k=top_k,
            paper_id=paper_id,
            threshold=threshold,
            offset=offset,
        )

    def get_stats(self) -> Dict:
        """获取向量库统计"""
        return self.store.get_stats()

    def delete_by_paper(self, paper_id: str):
        """删除指定论文的所有chunk"""
        self.store.delete_by_paper(paper_id)

    def clear_all(self):
        """清空所有向量数据"""
        self.store.clear_all()
