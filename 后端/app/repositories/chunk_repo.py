"""文本块数据访问 - 分页 + 二进制序列化 + zlib压缩"""
import struct
import zlib
from typing import List, Dict, Optional

from app.repositories.base import BaseRepository
from app.core.database import get_conn


def _pack_vector(vec: List[float], compress: bool = True) -> bytes:
    """float列表 → 二进制BLOB (前缀0x01=压缩, 0x00=原始)"""
    data = struct.pack(f'{len(vec)}f', *vec)
    if compress and len(data) > 256:
        # 仅对大向量压缩 (小向量压缩可能反而膨胀)
        compressed = zlib.compress(data, level=6)
        if len(compressed) < len(data):
            return b'\x01' + compressed
    return b'\x00' + data


def _unpack_vector(data: bytes, dim: int, compressed: bool = True) -> Optional[List[float]]:
    """二进制BLOB → float列表 (自动检测压缩标志)"""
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


class ChunkRepository(BaseRepository):
    mysql_table = "chunks"
    mysql_primary_key = "id"

    def find_by_paper(
        self,
        paper_id: str,
        offset: int = 0,
        limit: int = 10000,
    ) -> List[Dict]:
        """分页查询某论文的所有chunk"""
        try:
            return self._mysql_query(
                "SELECT * FROM chunks WHERE paper_id = %s "
                "ORDER BY chunk_index LIMIT %s OFFSET %s",
                (paper_id, limit, offset)
            )
        except Exception:
            return []

    def insert_batch(
        self,
        chunks: List[Dict],
        paper_id: str,
        vectors: Optional[List[List[float]]] = None,
    ):
        """批量插入chunk (二进制序列化向量)"""
        try:
            with get_conn() as conn:
                cursor = conn.cursor()
                for i, c in enumerate(chunks):
                    vec_blob = None
                    dim = 768
                    if vectors and i < len(vectors) and vectors[i]:
                        vec = vectors[i]
                        dim = len(vec)
                        vec_blob = _pack_vector(vec, compress=True)

                    cursor.execute(
                        """INSERT INTO chunks
                           (id, paper_id, chunk_index, text_content, preview,
                            section, embedding, embedding_dim, metadata_json)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON DUPLICATE KEY UPDATE
                           text_content=VALUES(text_content),
                           embedding=VALUES(embedding),
                           embedding_dim=VALUES(embedding_dim)""",
                        (
                            c.get("id", ""),
                            paper_id,
                            i,
                            c.get("text", ""),
                            c.get("preview", ""),
                            c.get("metadata", {}).get("section", ""),
                            vec_blob,
                            dim,
                            c.get("metadata", {}),
                        )
                    )
                print(f"[ChunkRepo] Batch insert {len(chunks)} chunks")
        except Exception as e:
            print(f"[ChunkRepo] Batch insert failed: {e}")

    def get_all_with_embeddings(
        self,
        offset: int = 0,
        limit: int = 100000,
    ) -> List[Dict]:
        """分页获取所有含向量的chunk (避免一次加载太多)"""
        try:
            rows = self._mysql_query(
                "SELECT id, paper_id, text_content, preview, embedding, "
                "embedding_dim, metadata_json FROM chunks "
                "WHERE embedding IS NOT NULL ORDER BY chunk_index "
                "LIMIT %s OFFSET %s",
                (limit, offset)
            )
            result = []
            for row in rows:
                vec = None
                if row.get("embedding") and row.get("embedding_dim"):
                    dim = row["embedding_dim"]
                    vec = _unpack_vector(row["embedding"], dim)
                result.append({
                    "id": row["id"],
                    "paper_id": row["paper_id"],
                    "text": row.get("text_content", ""),
                    "preview": row.get("preview", ""),
                    "vector": vec,
                    "metadata": row.get("metadata_json", {}),
                })
            return result
        except Exception:
            return []

    def get_embedding_batch(
        self,
        chunk_ids: List[str],
    ) -> List[Dict]:
        """按ID列表精确获取向量 (用于缓存预热)"""
        if not chunk_ids:
            return []
        placeholders = ", ".join(["%s"] * len(chunk_ids))
        try:
            rows = self._mysql_query(
                f"SELECT id, paper_id, embedding, embedding_dim FROM chunks "
                f"WHERE id IN ({placeholders}) AND embedding IS NOT NULL",
                tuple(chunk_ids)
            )
            result = []
            for row in rows:
                vec = None
                if row.get("embedding") and row.get("embedding_dim"):
                    vec = _unpack_vector(row["embedding"], row["embedding_dim"])
                if vec:
                    result.append({
                        "id": row["id"],
                        "paper_id": row["paper_id"],
                        "vector": vec,
                    })
            return result
        except Exception:
            return []

    def count(self, paper_id: Optional[str] = None) -> int:
        """统计chunk数 (可选按论文过滤)"""
        try:
            if paper_id:
                row = self._mysql_query_one(
                    "SELECT COUNT(*) as cnt FROM chunks WHERE paper_id = %s",
                    (paper_id,)
                )
            else:
                row = self._mysql_query_one("SELECT COUNT(*) as cnt FROM chunks")
            return row["cnt"] if row else 0
        except Exception:
            return 0

    def delete_by_paper(self, paper_id: str):
        """删除某论文的所有chunk"""
        try:
            self._mysql_execute(
                "DELETE FROM chunks WHERE paper_id = %s", (paper_id,)
            )
        except Exception:
            pass
