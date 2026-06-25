"""文本块数据访问"""
from typing import List, Dict, Optional
from app.repositories.base import BaseRepository
from app.core.database import get_conn


class ChunkRepository(BaseRepository):
    mysql_table = "chunks"
    mysql_primary_key = "id"

    def find_by_paper(self, paper_id: str) -> List[Dict]:
        """查询某论文的所有chunk"""
        try:
            return self._mysql_query(
                "SELECT * FROM chunks WHERE paper_id = %s ORDER BY chunk_index",
                (paper_id,)
            )
        except Exception:
            return []

    def insert_batch(self, chunks: List[Dict], paper_id: str, vectors: Optional[List] = None):
        """批量插入chunk（含向量）"""
        import struct
        try:
            with get_conn() as conn:
                cursor = conn.cursor()
                for i, c in enumerate(chunks):
                    vec_blob = None
                    if vectors and i < len(vectors) and vectors[i]:
                        vec = vectors[i]
                        vec_blob = struct.pack(f'{len(vec)}f', *vec)

                    cursor.execute(
                        """INSERT INTO chunks (id, paper_id, chunk_index, text_content, preview, section, embedding, embedding_dim, metadata_json)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON DUPLICATE KEY UPDATE text_content=VALUES(text_content), embedding=VALUES(embedding)""",
                        (
                            c.get("id", ""), paper_id, i,
                            c.get("text", ""), c.get("preview", ""), c.get("metadata", {}).get("section", ""),
                            vec_blob,
                            len(vectors[i]) if vectors and i < len(vectors) else 768,
                            c.get("metadata", {}),
                        )
                    )
                print(f"[ChunkRepo] 批量插入 {len(chunks)} chunks")
        except Exception as e:
            print(f"[ChunkRepo] 批量插入失败: {e}")

    def get_all_with_embeddings(self) -> List[Dict]:
        """获取所有含向量的chunk"""
        import struct
        try:
            rows = self._mysql_query(
                "SELECT id, paper_id, text_content, preview, embedding, embedding_dim, metadata_json FROM chunks WHERE embedding IS NOT NULL"
            )
            result = []
            for row in rows:
                vec = None
                if row.get("embedding") and row.get("embedding_dim"):
                    try:
                        dim = row["embedding_dim"]
                        vec = list(struct.unpack(f'{dim}f', row["embedding"]))
                    except Exception:
                        pass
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

    def count(self) -> int:
        try:
            row = self._mysql_query_one("SELECT COUNT(*) as cnt FROM chunks")
            return row["cnt"] if row else 0
        except Exception:
            return 0

    def delete_by_paper(self, paper_id: str):
        try:
            self._mysql_execute("DELETE FROM chunks WHERE paper_id = %s", (paper_id,))
        except Exception:
            pass
