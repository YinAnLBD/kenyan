"""
MySQL向量存储 - BGE Embedding + MySQL BLOB存储
"""
import os
import re
import json
import hashlib
import numpy as np
from typing import List, Dict, Optional

from app.core.config import settings
from app.repositories.chunk_repo import ChunkRepository


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """余弦相似度"""
    if not a or not b or len(a) != len(b):
        return 0.0
    import numpy as np
    a_np = np.array(a)
    b_np = np.array(b)
    dot = np.dot(a_np, b_np)
    norm = np.linalg.norm(a_np) * np.linalg.norm(b_np) + 1e-8
    return float(dot / norm)


class MySQLVectorStore:
    """MySQL向量存储"""

    _encoder = None
    _embedding_dim = 768

    @classmethod
    def get_encoder(cls):
        if cls._encoder is None:
            try:
                from sentence_transformers import SentenceTransformer
                cls._encoder = SentenceTransformer('BAAI/bge-small-en-v1.5')
                cls._embedding_dim = cls._encoder.get_sentence_embedding_dimension()
                print(f"[VectorStore] BGE encoder loaded, dim={cls._embedding_dim}")
            except ImportError:
                cls._encoder = "fallback"
                print("[VectorStore] BGE not available, using fallback")
        return cls._encoder

    @classmethod
    def encode_batch(cls, texts: List[str]) -> List[List[float]]:
        encoder = cls.get_encoder()
        if encoder == "fallback":
            return cls._fallback_encode(texts)
        try:
            return encoder.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()
        except Exception:
            return cls._fallback_encode(texts)

    @classmethod
    def encode_single(cls, text: str) -> List[float]:
        return cls.encode_batch([text])[0]

    @classmethod
    def _fallback_encode(cls, texts: List[str]) -> List[List[float]]:
        import math
        vocab = {}
        all_tokens = []
        for text in texts:
            words = re.findall(r'[a-zA-Z]{2,}', text.lower())
            chinese = re.findall(r'[\u4e00-\u9fff]', text)
            tokens = words + chinese
            all_tokens.append(tokens)
            for t in tokens:
                vocab[t] = vocab.get(t, 0) + 1
        vocab = {t: c for t, c in vocab.items() if c > 1}
        vocab_list = list(vocab.keys())[:cls._embedding_dim]

        vectors = []
        for tokens in all_tokens:
            vec = [0.0] * cls._embedding_dim
            if not vocab_list:
                vectors.append(vec)
                continue
            for token in tokens:
                if token in vocab_list:
                    idx = vocab_list.index(token) % cls._embedding_dim
                    tf = tokens.count(token) / max(len(tokens), 1)
                    idf = math.log(len(texts) / max(vocab.get(token, 1), 1)) + 1
                    vec[idx] += tf * idf
            norm = np.linalg.norm(vec) + 1e-8
            vectors.append((np.array(vec) / norm).tolist())
        return vectors

    @classmethod
    def search(cls, query: str, top_k: int = 5, paper_id: str = None) -> List[Dict]:
        query_vec = cls.encode_single(query)
        chunk_repo = ChunkRepository()

        if paper_id:
            candidates = chunk_repo.find_by_paper(paper_id)
        else:
            candidates = chunk_repo.get_all_with_embeddings()

        results = []
        for doc in candidates:
            if doc.get("vector") and len(doc["vector"]) > 0:
                sim = cosine_similarity(query_vec, doc["vector"])
                results.append({
                    "text": doc.get("text", ""),
                    "score": sim,
                    "metadata": doc.get("metadata", {}),
                    "paper_id": doc.get("paper_id", ""),
                    "preview": doc.get("preview", ""),
                })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def add_documents(self, chunks: List[Dict], paper_id: str = None):
        """添加文档块到向量库"""
        texts = [chunk["text"] for chunk in chunks]
        if not texts:
            return

        vectors = self.__class__.encode_batch(texts)
        chunk_repo = ChunkRepository()

        for i, c in enumerate(chunks):
            c["id"] = hashlib.md5(c["text"].encode()).hexdigest()[:12]

        try:
            chunk_repo.insert_batch(chunks, paper_id, vectors)
            print(f"[VectorStore] 存储 {len(chunks)} chunks")
        except Exception as e:
            print(f"[VectorStore] 存储失败: {e}")


# 全局单例
vector_store = MySQLVectorStore()
