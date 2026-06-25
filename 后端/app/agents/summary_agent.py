"""
知识库构建Agent - 语义分块 + 向量化 + MySQL存储
"""
import hashlib
from typing import Dict, List
from app.agents.base import BaseAgent
from app.agents.bus import MessageBus
from app.vectordb.chunker import TextChunker
from app.vectordb.store import vector_store
from app.repositories.chunk_repo import ChunkRepository


class KnowledgeBaseAgent(BaseAgent):
    """知识库构建Agent"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("KBAgent", bus, paper_id)
        self.chunker = TextChunker()
        self.capabilities = ["text_chunking", "vectorization", "semantic_indexing"]

    def run(self, text: str = None, paper_id: str = None, sections: List[Dict] = None,
            metadata: Dict = None, **kwargs) -> Dict:
        text = text or self.bb_get("full_text", "")
        paper_id = paper_id or self.paper_id or ""
        sections = sections or self.bb_get("sections", [])
        metadata = metadata or self.bb_get("metadata", {})

        self.log_event("start", {"text_len": len(text)})

        chunks = self.chunker.chunk_semantic(text, sections=sections, metadata=metadata)
        self.log_event("chunked", {"chunks": len(chunks)})

        if not chunks:
            self.log_event("no_chunks", {"error": "文本分块后为空"})
            self.bb_put("chunks_count", 0)
            return {"status": "warning", "chunks_count": 0, "paper_id": paper_id}

        try:
            chunk_repo = ChunkRepository()
            for i, c in enumerate(chunks):
                c["id"] = hashlib.md5(c["text"].encode()).hexdigest()[:12]

            vector_store.add_documents(chunks, paper_id=paper_id)
            stored_count = len(chunks)
            chunk_count = chunk_repo.count()
            print(f"[KBAgent] 向量化完成: {stored_count} chunks, MySQL总计={chunk_count}")
            self.log_event("vectorized", {"chunks": stored_count})
        except Exception as e:
            self.log_event("vectorize_failed", {"error": str(e)[:200]})
            print(f"[KBAgent] 向量化失败: {e}")
            # 回退：直接写MySQL（无嵌入）
            try:
                chunk_repo = ChunkRepository()
                for i, c in enumerate(chunks):
                    c["id"] = hashlib.md5(c["text"].encode()).hexdigest()[:12]
                chunk_repo.insert_batch(chunks, paper_id, None)
            except Exception as e2:
                print(f"[KBAgent] 回退存储也失败: {e2}")

        self.bb_put("chunks_count", len(chunks))
        self.broadcast({"event": "kb_built", "chunks": len(chunks)})

        return {"status": "success", "chunks_count": len(chunks), "paper_id": paper_id}
