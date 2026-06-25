"""用户数据访问"""
from typing import Optional, List, Dict
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    mysql_table = "users"
    mysql_primary_key = "id"

    def get_by_username(self, username: str) -> Optional[Dict]:
        return self._mysql_query_one(
            "SELECT * FROM users WHERE username = %s", (username,)
        )

    def get_by_id(self, user_id: int) -> Optional[Dict]:
        return self._mysql_query_one(
            "SELECT * FROM users WHERE id = %s", (user_id,)
        )

    def create(self, username: str, password_hash: str, role: str = "researcher",
               email: str = "", display_name: str = "") -> int:
        try:
            return self._mysql_execute(
                """INSERT INTO users (username, password_hash, role, email, display_name)
                   VALUES (%s, %s, %s, %s, %s)""",
                (username, password_hash, role, email, display_name)
            )
        except Exception:
            return 0

    def list_all(self) -> List[Dict]:
        return self._mysql_query("SELECT * FROM users ORDER BY created_at DESC")

    def count(self) -> int:
        row = self._mysql_query_one("SELECT COUNT(*) as cnt FROM users")
        return row["cnt"] if row else 0

    def update(self, user_id: int, fields: Dict) -> bool:
        return super().update(user_id, fields)

    def delete(self, user_id: int) -> bool:
        return super().delete(user_id)
