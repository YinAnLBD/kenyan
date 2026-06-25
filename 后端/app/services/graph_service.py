"""
知识图谱服务
"""
from typing import List, Dict, Optional
from app.repositories.kg_repo import KGRepository


class GraphService:
    """知识图谱业务逻辑"""

    def __init__(self):
        self.kg_repo = KGRepository()

    def get_graph(self) -> Dict:
        """获取完整知识图谱"""
        entities = self.kg_repo.find_entities()
        relations = self.kg_repo.find_relations()
        return {
            "entities": entities,
            "relations": relations,
            "total_entities": len(entities),
            "total_relations": len(relations),
        }

    def get_entity(self, name: str) -> Optional[Dict]:
        """获取单个实体详情"""
        return self.kg_repo.find_entity_by_name(name)

    def get_by_type(self, entity_type: str) -> List[Dict]:
        """按类型获取实体"""
        return self.kg_repo.find_entity_by_type(entity_type)

    def upsert_entity(self, entity: Dict):
        """插入或更新实体"""
        self.kg_repo.upsert_entity(entity)

    def add_relation(self, relation: Dict):
        """添加关系"""
        self.kg_repo.insert_relation(relation)

    def remove_paper(self, paper_id: str):
        """移除论文相关的KG数据"""
        self.kg_repo.delete_by_paper(paper_id)
