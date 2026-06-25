"""
BaseRepository - MySQL优先 + JSON兜底的双写策略模板
所有Repository继承此类，自动获得MySQL/JSON双活能力
"""
import json
import os
from datetime import datetime, date
from typing import List, Dict, Any, Optional
from contextlib import contextmanager

from app.core.database import get_conn
from app.core.config import settings
from pymysql.cursors import DictCursor


def _json_serializer(obj):
    """处理datetime等不可序列化类型"""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


class BaseRepository:
    """MySQL优先 + JSON自动兜底的数据访问基类"""

    # 子类覆盖
    json_path: str = ""              # JSON文件路径
    mysql_table: str = ""            # MySQL表名
    mysql_primary_key: str = "id"    # 主键字段名

    # ---- JSON 文件读写 ----
    def _load_json(self) -> List[Dict]:
        """加载JSON数据"""
        if not self.json_path or not os.path.exists(self.json_path):
            return []
        try:
            with open(self.json_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def _save_json(self, data: List[Dict]):
        """原子写入JSON"""
        if not self.json_path:
            return
        tmp_path = self.json_path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2, default=_json_serializer)
            os.replace(tmp_path, self.json_path)
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

    # ---- MySQL 操作 ----
    def _mysql_execute(self, sql: str, params: tuple = None):
        """执行MySQL写操作"""
        with get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            return cursor.lastrowid

    def _mysql_query(self, sql: str, params: tuple = None) -> List[Dict]:
        """执行MySQL查询"""
        try:
            with get_conn() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, params)
                return cursor.fetchall()
        except Exception as e:
            print(f"[{self.__class__.__name__}] MySQL查询失败: {e}")
            return []

    def _mysql_query_one(self, sql: str, params: tuple = None) -> Optional[Dict]:
        """执行MySQL查询，返回单条"""
        rows = self._mysql_query(sql, params)
        return rows[0] if rows else None

    # ---- 通用CRUD（子类可覆盖特定方法） ----
    def find_all(self) -> List[Dict]:
        """查询全部：MySQL优先，JSON兜底"""
        try:
            rows = self._mysql_query(f"SELECT * FROM {self.mysql_table}")
            if rows:
                return rows
        except Exception:
            pass
        return self._load_json()

    def find_by_id(self, id_val: Any) -> Optional[Dict]:
        """按主键查询"""
        try:
            return self._mysql_query_one(
                f"SELECT * FROM {self.mysql_table} WHERE {self.mysql_primary_key} = %s",
                (id_val,)
            )
        except Exception:
            pass
        for row in self._load_json():
            if row.get(self.mysql_primary_key) == id_val:
                return row
        return None

    def insert(self, entity: Dict):
        """插入：MySQL优先，JSON同步"""
        try:
            fields = [k for k in entity.keys() if not k.startswith("_")]
            placeholders = ", ".join(["%s"] * len(fields))
            columns = ", ".join(f"`{f}`" for f in fields)
            sql = f"INSERT INTO {self.mysql_table} ({columns}) VALUES ({placeholders})"
            values = tuple(self._serialize_val(entity.get(f)) for f in fields)
            self._mysql_execute(sql, values)
        except Exception as e:
            print(f"[{self.__class__.__name__}] MySQL插入失败: {e}")
        # JSON兜底
        self._json_upsert(entity)

    def update(self, id_val: Any, fields: Dict):
        """更新：MySQL优先，JSON同步"""
        mysql_ok = False
        try:
            set_clauses = ", ".join(f"`{k}` = %s" for k in fields)
            values = tuple(self._serialize_val(v) for v in fields.values()) + (id_val,)
            sql = f"UPDATE {self.mysql_table} SET {set_clauses} WHERE {self.mysql_primary_key} = %s"
            self._mysql_execute(sql, values)
            mysql_ok = True
        except Exception:
            pass
        # JSON兜底
        self._json_update(id_val, fields)
        return mysql_ok

    def delete(self, id_val: Any) -> bool:
        """删除：MySQL优先，JSON同步"""
        mysql_ok = False
        try:
            sql = f"DELETE FROM {self.mysql_table} WHERE {self.mysql_primary_key} = %s"
            self._mysql_execute(sql, (id_val,))
            mysql_ok = True
        except Exception:
            pass
        # JSON兜底
        self._json_delete(id_val)
        return mysql_ok

    # ---- JSON 兜底操作 ----
    def _json_upsert(self, entity: Dict):
        """JSON中插入或更新记录"""
        if not self.json_path:
            return
        data = self._load_json()
        pk = entity.get(self.mysql_primary_key)
        found = False
        for i, row in enumerate(data):
            if row.get(self.mysql_primary_key) == pk:
                data[i] = {**row, **entity}
                found = True
                break
        if not found:
            data.append(entity)
        self._save_json(data)

    def _json_update(self, id_val: Any, fields: Dict):
        """JSON中更新记录"""
        if not self.json_path:
            return
        data = self._load_json()
        for row in data:
            if row.get(self.mysql_primary_key) == id_val:
                row.update(fields)
                break
        self._save_json(data)

    def _json_delete(self, id_val: Any):
        """JSON中删除记录"""
        if not self.json_path:
            return
        data = self._load_json()
        data = [r for r in data if r.get(self.mysql_primary_key) != id_val]
        self._save_json(data)

    def _serialize_val(self, val: Any) -> Any:
        """将Python值转为MySQL存储格式"""
        if isinstance(val, (datetime, date)):
            return val.isoformat()
        if isinstance(val, (list, dict)):
            return json.dumps(val, ensure_ascii=False, default=_json_serializer)
        if isinstance(val, bool):
            return int(val)
        return val
