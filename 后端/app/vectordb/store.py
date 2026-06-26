"""
MySQL向量存储 - FAISS索引加速 + 内存LRU缓存 + 阈值过滤 + 分页检索
========================================================================
解决问题:
  1. 全量暴力遍历 → FAISS IVF/Flat 索引 (自动按数据量选择索引类型)
  2. 向量序列化 → struct.pack 二进制 + 可选 zlib 压缩
  3. 无持久化缓存 → FAISS索引磁盘持久化, 启动时自动加载
  4. TF-IDF降级弱 → BGE → MiniLM → TF-IDF 三级回退
  5. 缺少删除/更新 → delete_by_paper / update_chunk / clear_all
  6. 内存OOM风险 → FAISS IVF索引 + LRU缓存限制
  7. 无阈值过滤 → threshold参数过滤低相似度结果
"""
import os
import re
import json
import struct
import zlib
import hashlib
import time
from typing import List, Dict, Optional, Tuple
from collections import OrderedDict
import threading

import numpy as np

from app.core.config import settings
from app.repositories.chunk_repo import ChunkRepository


# ============================================================================
# LRU向量缓存 - 限制内存占用
# ============================================================================
class LRUVectorCache:
    """线程安全的LRU向量缓存, 限制最大条目数"""

    def __init__(self, max_size: int = 20000):
        self._cache: OrderedDict = OrderedDict()
        self._max_size = max_size
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[np.ndarray]:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self._hits += 1
                return self._cache[key].copy()
            self._misses += 1
        return None

    def put(self, key: str, vec: np.ndarray):
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self._cache[key] = vec.copy()
            else:
                if len(self._cache) >= self._max_size:
                    self._cache.popitem(last=False)
                self._cache[key] = vec.copy()

    def put_batch(self, items: List[Tuple[str, np.ndarray]]):
        with self._lock:
            for key, vec in items:
                if key in self._cache:
                    self._cache.move_to_end(key)
                elif len(self._cache) >= self._max_size:
                    self._cache.popitem(last=False)
                self._cache[key] = vec.copy()

    def remove(self, key: str):
        with self._lock:
            self._cache.pop(key, None)

    def clear(self):
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def __len__(self) -> int:
        return len(self._cache)

    @property
    def hit_rate(self) -> float:
        total = self._hits + self._misses
        return self._hits / max(total, 1)


# ============================================================================
# MySQLVectorStore - FAISS加速的主存储类
# ============================================================================
class MySQLVectorStore:
    """MySQL向量存储: FAISS索引 + 内存缓存 + 阈值过滤"""

    # 类级别单例状态
    _encoder = None
    _fallback_encoder = None
    _embedding_dim = 768
    _faiss_index = None       # FAISS索引实例
    _index_map: List[Dict] = []  # FAISS索引位置 → chunk元数据映射
    _cache = LRUVectorCache()
    _initialized = False
    _init_lock = threading.Lock()

    # ---- 编码器管理 (三级回退: BGE → MiniLM → TF-IDF) ----

    @classmethod
    def get_encoder(cls):
        """获取主编码器 BAAI/bge-small-en-v1.5"""
        if cls._encoder is None:
            try:
                from sentence_transformers import SentenceTransformer
                cls._encoder = SentenceTransformer('BAAI/bge-small-en-v1.5')
                cls._embedding_dim = cls._encoder.get_sentence_embedding_dimension()
                print(f"[VectorStore] BGE encoder loaded, dim={cls._embedding_dim}")
            except Exception as e:
                cls._encoder = "unavailable"
                print(f"[VectorStore] BGE unavailable ({e}), trying MiniLM fallback...")
        return cls._encoder if cls._encoder != "unavailable" else None

    @classmethod
    def get_fallback_encoder(cls):
        """获取备选编码器 all-MiniLM-L6-v2 (轻量, 384维)"""
        if cls._fallback_encoder is None:
            try:
                from sentence_transformers import SentenceTransformer
                cls._fallback_encoder = SentenceTransformer('all-MiniLM-L6-v2')
                print(f"[VectorStore] MiniLM fallback encoder loaded, dim=384")
            except Exception as e:
                cls._fallback_encoder = "unavailable"
                print(f"[VectorStore] MiniLM unavailable ({e}), using TF-IDF")
        return cls._fallback_encoder if cls._fallback_encoder != "unavailable" else None

    @classmethod
    def _get_active_encoder(cls):
        """获取当前可用的最佳编码器"""
        enc = cls.get_encoder()
        if enc:
            return enc, "bge"
        enc = cls.get_fallback_encoder()
        if enc:
            return enc, "minilm"
        return None, "tfidf"

    @classmethod
    def encode_batch(cls, texts: List[str]) -> np.ndarray:
        """编码文本批次, 返回 (N, dim) float32 ndarray"""
        encoder, source = cls._get_active_encoder()
        if encoder:
            try:
                result = encoder.encode(
                    texts,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
                if isinstance(result, np.ndarray):
                    return result.astype(np.float32)
                return np.array(result, dtype=np.float32)
            except Exception as e:
                print(f"[VectorStore] Encoding failed: {e}, falling back to TF-IDF")
        return cls._fallback_tfidf(texts)

    @classmethod
    def encode_single(cls, text: str) -> np.ndarray:
        return cls.encode_batch([text])[0]

    @classmethod
    def _fallback_tfidf(cls, texts: List[str]) -> np.ndarray:
        """改进的TF-IDF fallback (终极回退)"""
        import math
        vocab: Dict[str, int] = {}
        all_tokens: List[List[str]] = []

        for text in texts:
            words = re.findall(r'[a-zA-Z]{2,}', text.lower())
            chinese = re.findall(r'[\u4e00-\u9fff]', text)
            tokens = words + chinese
            if not tokens:
                tokens = ['__empty__']
            all_tokens.append(tokens)
            for t in tokens:
                vocab[t] = vocab.get(t, 0) + 1

        # 过滤罕见词
        vocab = {t: c for t, c in vocab.items() if c > 1}
        vocab_list = list(vocab.keys())[:cls._embedding_dim]

        vectors = np.zeros((len(texts), cls._embedding_dim), dtype=np.float32)
        if not vocab_list:
            return vectors

        for i, tokens in enumerate(all_tokens):
            for token in tokens:
                if token in vocab_list:
                    idx = vocab_list.index(token) % cls._embedding_dim
                    tf = tokens.count(token) / max(len(tokens), 1)
                    idf = math.log(len(texts) / max(vocab.get(token, 1), 1)) + 1
                    vectors[i, idx] += tf * idf

            norm = np.linalg.norm(vectors[i]) + 1e-8
            vectors[i] /= norm

        return vectors

    # ==================== FAISS 索引管理 ====================

    @classmethod
    def _get_faiss_path(cls) -> str:
        return os.path.join(settings.VECTOR_DIR, "faiss_index.bin")

    @classmethod
    def _get_index_map_path(cls) -> str:
        return os.path.join(settings.VECTOR_DIR, "index_map.json")

    @classmethod
    def init_index(cls, force_rebuild: bool = False):
        """初始化FAISS索引: 磁盘加载 → MySQL重建 → 保存磁盘"""
        with cls._init_lock:
            if cls._initialized and not force_rebuild:
                return

            # 1. 尝试从磁盘加载
            if not force_rebuild and cls._load_faiss_index():
                cls._initialized = True
                return

            # 2. 从MySQL重建
            cls._build_faiss_index()
            cls._save_faiss_index()
            cls._initialized = True

    @classmethod
    def _build_faiss_index(cls):
        """从MySQL全量重建FAISS索引"""
        chunk_repo = ChunkRepository()
        rows = chunk_repo.get_all_with_embeddings()

        if not rows:
            cls._faiss_index = None
            cls._index_map = []
            print("[VectorStore] No vectors in DB, index cleared")
            return

        vectors = []
        cls._index_map = []

        for row in rows:
            vec = row.get("vector")
            if vec and len(vec) > 0:
                vectors.append(np.array(vec, dtype=np.float32))
                cls._index_map.append({
                    "id": row.get("id", ""),
                    "paper_id": row.get("paper_id", ""),
                    "text": row.get("text", ""),
                    "preview": row.get("preview", ""),
                    "metadata": row.get("metadata", {}),
                })

        if not vectors:
            cls._faiss_index = None
            cls._index_map = []
            return

        vec_matrix = np.stack(vectors).astype(np.float32)
        dim = vec_matrix.shape[1]
        n = vec_matrix.shape[0]
        cls._embedding_dim = dim

        try:
            import faiss

            if n < 1000:
                # 小数据量: 精确内积搜索 (归一化后等价于余弦相似度)
                index = faiss.IndexFlatIP(dim)
            elif n < 50000:
                # 中等数据量: IVF倒排索引
                nlist = max(4, min(int(np.sqrt(n)), 256))
                quantizer = faiss.IndexFlatIP(dim)
                index = faiss.IndexIVFFlat(quantizer, dim, nlist, faiss.METRIC_INNER_PRODUCT)
                index.train(vec_matrix)
                index.nprobe = min(nlist, 16)  # 搜索时探测的聚类数
            else:
                # 大数据量: IVF + PQ 乘积量化
                nlist = min(int(np.sqrt(n)), 1024)
                m = min(dim // 2, 64)
                quantizer = faiss.IndexFlatIP(dim)
                index = faiss.IndexIVFPQ(quantizer, dim, nlist, m, 8)
                index.train(vec_matrix)
                index.nprobe = min(nlist, 16)

            index.add(vec_matrix)
            cls._faiss_index = index
            print(f"[VectorStore] FAISS index built: {n} vectors, dim={dim}, "
                  f"type={type(index).__name__}, nlist={getattr(index, 'nlist', 'N/A')}")

        except ImportError:
            print("[VectorStore] FAISS not installed, using brute-force search")
            cls._faiss_index = None
        except Exception as e:
            print(f"[VectorStore] FAISS build failed: {e}, using brute-force")
            cls._faiss_index = None

    @classmethod
    def _save_faiss_index(cls):
        """持久化FAISS索引到磁盘"""
        if cls._faiss_index is None:
            return
        try:
            import faiss
            faiss.write_index(cls._faiss_index, cls._get_faiss_path())
            with open(cls._get_index_map_path(), "w", encoding="utf-8") as f:
                json.dump(cls._index_map, f, ensure_ascii=False)
            print(f"[VectorStore] Index saved: {cls._faiss_index.ntotal} vectors")
        except Exception as e:
            print(f"[VectorStore] Save failed: {e}")

    @classmethod
    def _load_faiss_index(cls) -> bool:
        """从磁盘加载FAISS索引"""
        idx_path = cls._get_faiss_path()
        map_path = cls._get_index_map_path()
        if not (os.path.exists(idx_path) and os.path.exists(map_path)):
            return False
        try:
            import faiss
            cls._faiss_index = faiss.read_index(idx_path)
            with open(map_path, "r", encoding="utf-8") as f:
                cls._index_map = json.load(f)
            print(f"[VectorStore] Index loaded from disk: {cls._faiss_index.ntotal} vectors")
            return True
        except Exception as e:
            print(f"[VectorStore] Load failed: {e}, will rebuild")
            return False

    # ==================== 检索 ====================

    @classmethod
    def search(
        cls,
        query: str,
        top_k: int = 5,
        paper_id: Optional[str] = None,
        threshold: float = 0.0,
        offset: int = 0,
    ) -> List[Dict]:
        """
        向量检索 (保持向后兼容的返回格式).

        Args:
            query: 查询文本
            top_k: 返回数量上限
            paper_id: 限定论文范围 (None = 全局搜索)
            threshold: 相似度阈值 (0~1), 低于此值的结果被过滤
            offset: 分页偏移量

        Returns:
            [{"text", "score", "metadata", "paper_id", "preview"}, ...]
        """
        t0 = time.perf_counter()

        # 编码查询向量
        query_vec = cls.encode_single(query)

        # FAISS检索 → 内存兜底
        results = cls._search_faiss(query_vec, paper_id, threshold)
        if results is None:
            results = cls._search_bruteforce(query_vec, paper_id, threshold)

        elapsed = (time.perf_counter() - t0) * 1000

        if elapsed > 100:
            print(f"[VectorStore] Search slow: {elapsed:.1f}ms, query='{query[:50]}...'")

        # 分页
        if offset > 0:
            results = results[offset:]
        return results[:top_k]

    @classmethod
    def search_with_stats(
        cls,
        query: str,
        top_k: int = 5,
        paper_id: Optional[str] = None,
        threshold: float = 0.0,
        offset: int = 0,
    ) -> Dict:
        """带统计信息的检索 (新增接口, 向后兼容)"""
        results = cls.search(query, top_k=top_k, paper_id=paper_id,
                             threshold=threshold, offset=offset)
        return {
            "results": results,
            "total": len(cls._index_map) if cls._faiss_index else ChunkRepository().count(),
            "query_time_ms": 0,  # 兼容
            "threshold": threshold,
        }

    @classmethod
    def _search_faiss(
        cls, query_vec: np.ndarray, paper_id: Optional[str], threshold: float
    ) -> Optional[List[Dict]]:
        """使用FAISS索引检索 (返回None表示FAISS不可用)"""
        if cls._faiss_index is None:
            return None

        try:
            import faiss

            total = cls._faiss_index.ntotal
            # 召回足够多用于后续过滤
            k = total if paper_id else min(total, cls._faiss_index.ntotal)

            distances, indices = cls._faiss_index.search(
                query_vec.reshape(1, -1).astype(np.float32), k
            )

            results = []
            for dist, idx in zip(distances[0], indices[0]):
                if idx < 0 or idx >= len(cls._index_map):
                    continue

                score = float(dist)
                if threshold > 0 and score < threshold:
                    continue

                meta = cls._index_map[idx]
                if paper_id and meta.get("paper_id") != paper_id:
                    continue

                results.append({
                    "text": meta.get("text", ""),
                    "score": score,
                    "metadata": meta.get("metadata", {}),
                    "paper_id": meta.get("paper_id", ""),
                    "preview": meta.get("preview", ""),
                })

            return results

        except Exception as e:
            print(f"[VectorStore] FAISS search error: {e}, falling back")
            return None

    @classmethod
    def _search_bruteforce(
        cls, query_vec: np.ndarray, paper_id: Optional[str], threshold: float
    ) -> List[Dict]:
        """暴力搜索 (FAISS不可用时的降级方案)"""
        chunk_repo = ChunkRepository()

        if paper_id:
            candidates = chunk_repo.find_by_paper(paper_id)
        else:
            candidates = chunk_repo.get_all_with_embeddings()

        if not candidates:
            return []

        # 批量计算余弦相似度
        candidate_vecs = []
        candidate_meta = []
        for doc in candidates:
            vec = doc.get("vector")
            if not vec or len(vec) == 0:
                continue
            candidate_vecs.append(np.array(vec, dtype=np.float32))
            candidate_meta.append({
                "text": doc.get("text", ""),
                "paper_id": doc.get("paper_id", ""),
                "preview": doc.get("preview", ""),
                "metadata": doc.get("metadata", {}),
            })

        if not candidate_vecs:
            return []

        # 向量化批量计算
        mat = np.stack(candidate_vecs)
        scores = np.dot(mat, query_vec) / (
            np.linalg.norm(mat, axis=1) * np.linalg.norm(query_vec) + 1e-8
        )

        results = []
        for i, score in enumerate(scores):
            s = float(score)
            if threshold > 0 and s < threshold:
                continue
            results.append({**candidate_meta[i], "score": s})

        results.sort(key=lambda x: x["score"], reverse=True)
        return results

    # ==================== 写操作 ====================

    def add_documents(self, chunks: List[Dict], paper_id: str = None):
        """添加文档块到向量库 + 增量更新FAISS索引"""
        texts = [chunk["text"] for chunk in chunks]
        if not texts:
            return

        # 编码
        vectors = self.__class__.encode_batch(texts)

        # 生成ID
        for i, c in enumerate(chunks):
            if not c.get("id"):
                c["id"] = hashlib.md5(c["text"].encode()).hexdigest()[:12]

        # 写入MySQL (ChunkRepository负责二进制序列化)
        chunk_repo = ChunkRepository()
        try:
            chunk_repo.insert_batch(chunks, paper_id, [v.tolist() for v in vectors])
            print(f"[VectorStore] Stored {len(chunks)} chunks for paper={paper_id}")
        except Exception as e:
            print(f"[VectorStore] MySQL storage failed: {e}")
            return

        # 增量更新FAISS索引
        self.__class__._add_to_faiss(chunks, vectors)

    @classmethod
    def _add_to_faiss(cls, chunks: List[Dict], vectors: np.ndarray):
        """增量更新FAISS索引 (追加新向量)"""
        import faiss
        if cls._faiss_index is None:
            cls._build_faiss_index()
            cls._save_faiss_index()
            return

        try:
            if vectors.shape[1] != cls._faiss_index.d:
                print("[VectorStore] Dimension mismatch, rebuilding index")
                cls._build_faiss_index()
                cls._save_faiss_index()
                return

            cls._faiss_index.add(vectors.astype(np.float32))
            for i, chunk in enumerate(chunks):
                cls._index_map.append({
                    "id": chunk.get("id", ""),
                    "paper_id": chunk.get("paper_id", ""),
                    "text": chunk.get("text", ""),
                    "preview": chunk.get("preview", ""),
                    "metadata": chunk.get("metadata", {}),
                })

            cls._save_faiss_index()
            print(f"[VectorStore] FAISS updated: +{len(chunks)} vectors, "
                  f"total={cls._faiss_index.ntotal}")

        except Exception as e:
            print(f"[VectorStore] FAISS update failed: {e}, rebuilding...")
            cls._build_faiss_index()
            cls._save_faiss_index()

    def delete_by_paper(self, paper_id: str):
        """删除指定论文的所有chunk + 重建索引"""
        repo = ChunkRepository()
        repo.delete_by_paper(paper_id)

        # 清理缓存
        cls = self.__class__
        to_remove = [k for k in cls._cache._cache if paper_id in str(k)]
        for k in to_remove:
            cls._cache.remove(k)

        print(f"[VectorStore] Deleted chunks for paper: {paper_id}")
        cls._build_faiss_index()
        cls._save_faiss_index()

    def clear_all(self):
        """清空所有向量数据 + 索引"""
        repo = ChunkRepository()
        try:
            repo._mysql_execute("DELETE FROM chunks")
            repo._mysql_execute("ALTER TABLE chunks AUTO_INCREMENT = 1")
        except Exception as e:
            print(f"[VectorStore] Clear DB failed: {e}")

        cls = self.__class__
        cls._faiss_index = None
        cls._index_map = []
        cls._cache.clear()

        # 删除磁盘缓存
        for p in [cls._get_faiss_path(), cls._get_index_map_path()]:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass

        print("[VectorStore] All vectors + index cleared")

    def update_chunk(self, chunk_id: str, fields: Dict):
        """更新单个chunk (文本变更时需重建索引)"""
        repo = ChunkRepository()
        repo.update(chunk_id, fields)

        cls = self.__class__
        cls._cache.remove(chunk_id)
        cls._build_faiss_index()
        cls._save_faiss_index()
        print(f"[VectorStore] Chunk updated: {chunk_id}")

    # ==================== 统计 ====================

    @classmethod
    def get_stats(cls) -> Dict:
        """获取向量库统计"""
        repo = ChunkRepository()
        total_db = repo.count()
        index_size = cls._faiss_index.ntotal if cls._faiss_index else 0
        has_faiss = cls._faiss_index is not None

        return {
            "total_chunks_db": total_db,
            "indexed_vectors": index_size,
            "embedding_dim": cls._embedding_dim,
            "faiss_available": has_faiss,
            "index_type": type(cls._faiss_index).__name__ if has_faiss else "brute_force",
            "cache_size": len(cls._cache),
            "cache_hit_rate": round(cls._cache.hit_rate, 3),
        }

    # ==================== 向量压缩辅助 ====================

    @staticmethod
    def pack_vector(vec: List[float], compress: bool = True) -> bytes:
        """将float列表序列化为二进制 (前缀0x01=压缩, 0x00=原始)"""
        data = struct.pack(f'{len(vec)}f', *vec)
        if compress and len(data) > 256:
            compressed = zlib.compress(data, level=6)
            if len(compressed) < len(data):
                return b'\x01' + compressed
        return b'\x00' + data

    @staticmethod
    def unpack_vector(data: bytes, dim: int, compressed: bool = True) -> Optional[List[float]]:
        """从二进制还原float列表 (自动检测压缩标志)"""
        try:
            if not data or len(data) < 2:
                return None
            flag = data[0]
            payload = data[1:]
            if flag == 0x01:
                payload = zlib.decompress(payload)
            return list(struct.unpack(f'{dim}f', payload))
        except Exception:
            return None


# ============================================================================
# 全局单例 + 启动初始化
# ============================================================================
vector_store = MySQLVectorStore()

# 模块加载时异步初始化FAISS索引 (在独立线程中执行, 避免阻塞启动)
def _lazy_init():
    try:
        MySQLVectorStore.init_index()
    except Exception as e:
        print(f"[VectorStore] Lazy init failed (non-fatal): {e}")

_init_thread = threading.Thread(target=_lazy_init, daemon=True)
_init_thread.start()
