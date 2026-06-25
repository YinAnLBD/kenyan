"""知识图谱数据访问"""
from typing import List, Dict
from app.repositories.base import BaseRepository
from app.core.database import get_conn


class KGRepository(BaseRepository):
    mysql_table = "kg_entities"
    mysql_primary_key = "id"

    def find_entities(self) -> List[Dict]:
        return self._mysql_query("SELECT * FROM kg_entities ORDER BY count_val DESC")

    def find_relations(self) -> List[Dict]:
        return self._mysql_query("SELECT * FROM kg_relations")

    def find_entity_by_type(self, entity_type: str) -> List[Dict]:
        return self._mysql_query(
            "SELECT * FROM kg_entities WHERE entity_type = %s ORDER BY count_val DESC",
            (entity_type,)
        )

    def find_entity_by_name(self, name: str) -> Dict:
        return self._mysql_query_one(
            "SELECT * FROM kg_entities WHERE name = %s", (name,)
        )

    def upsert_entity(self, entity: Dict):
        """插入或更新KG实体"""
        try:
            existing = self.find_entity_by_name(entity.get("name", ""))
            if existing:
                self.update(existing["id"], {
                    "count_val": existing.get("count_val", 1) + 1,
                    "papers_json": entity.get("papers_json", {}),
                })
            else:
                self.insert(entity)
        except Exception:
            pass

    def insert_relation(self, relation: Dict):
        try:
            self._mysql_execute(
                """INSERT INTO kg_relations (source_id, target_id, relation_type, label, paper_id)
                   VALUES (%s, %s, %s, %s, %s)""",
                (relation["source_id"], relation["target_id"],
                 relation.get("relation_type", ""), relation.get("label", ""),
                 relation.get("paper_id", ""))
            )
        except Exception:
            pass

    def delete_by_paper(self, paper_id: str):
        try:
            self._mysql_execute("DELETE FROM kg_relations WHERE paper_id = %s", (paper_id,))
        except Exception:
            pass
