"""
统一配置管理 - 从.env加载，提供全局Settings单例
"""
import os
from typing import Optional


def _load_env():
    """从 .env 文件加载环境变量"""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".env")
    if not os.path.exists(env_path):
        env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key, val = key.strip(), val.strip()
                if key not in os.environ:
                    os.environ[key] = val


_load_env()


class Settings:
    """全局配置单例"""

    # ---- 路径 ----
    @property
    def BASE_DIR(self) -> str:
        return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    @property
    def DATA_DIR(self) -> str:
        return os.path.join(self.BASE_DIR, "data")

    @property
    def UPLOAD_DIR(self) -> str:
        return os.path.join(self.DATA_DIR, "uploads")

    @property
    def PARSED_DIR(self) -> str:
        return os.path.join(self.DATA_DIR, "parsed")

    @property
    def EXPORT_DIR(self) -> str:
        return os.path.join(self.DATA_DIR, "exports")

    @property
    def PAPERS_DB_PATH(self) -> str:
        return os.path.join(self.DATA_DIR, "papers_db.json")

    @property
    def VECTOR_DIR(self) -> str:
        return os.path.join(self.DATA_DIR, "vector_store")

    @property
    def GRAPH_DIR(self) -> str:
        return os.path.join(self.DATA_DIR, "graph_store")

    @property
    def FRONTEND_DIR(self) -> str:
        return os.path.join(os.path.dirname(self.BASE_DIR), "前端")

    # ---- LLM ----
    @property
    def LLM_API_KEY(self) -> str:
        return os.environ.get("OPENAI_API_KEY", "sk-a3fed2539bf94bc99abc4742d858118e")

    @property
    def LLM_API_BASE(self) -> str:
        return os.environ.get("OPENAI_API_BASE", "https://api.deepseek.com")

    @property
    def LLM_MODEL(self) -> str:
        return os.environ.get("LLM_MODEL", "deepseek-chat")

    @property
    def DASHSCOPE_API_KEY(self) -> str:
        return os.environ.get("DASHSCOPE_API_KEY", "")

    # ---- MySQL ----
    @property
    def MYSQL_HOST(self) -> str:
        return os.environ.get("MYSQL_HOST", "localhost")

    @property
    def MYSQL_PORT(self) -> int:
        return int(os.environ.get("MYSQL_PORT", "3306"))

    @property
    def MYSQL_USER(self) -> str:
        return os.environ.get("MYSQL_USER", "root")

    @property
    def MYSQL_PASSWORD(self) -> str:
        return os.environ.get("MYSQL_PASSWORD", "")

    @property
    def MYSQL_DATABASE(self) -> str:
        return os.environ.get("MYSQL_DATABASE", "research_papers")

    # ---- JWT ----
    @property
    def JWT_SECRET(self) -> str:
        return os.environ.get("JWT_SECRET", "research-papers-jwt-secret-change-me")

    @property
    def JWT_EXPIRE_SECONDS(self) -> int:
        return 24 * 3600

    # ---- Chunking ----
    @property
    def CHUNK_SIZE(self) -> int:
        return int(os.environ.get("CHUNK_SIZE", "800"))

    @property
    def CHUNK_OVERLAP(self) -> int:
        return int(os.environ.get("CHUNK_OVERLAP", "150"))

    @property
    def EMBEDDING_DIM(self) -> int:
        return int(os.environ.get("EMBEDDING_DIM", "768"))


settings = Settings()

# 确保数据目录存在
for d in [settings.DATA_DIR, settings.UPLOAD_DIR, settings.PARSED_DIR,
          settings.EXPORT_DIR, settings.VECTOR_DIR, settings.GRAPH_DIR]:
    os.makedirs(d, exist_ok=True)

# 设置LLM环境变量默认值
os.environ.setdefault("OPENAI_API_KEY", settings.LLM_API_KEY)
os.environ.setdefault("OPENAI_API_BASE", settings.LLM_API_BASE)
os.environ.setdefault("LLM_MODEL", settings.LLM_MODEL)
