"""
MySQL 数据库连接池与Schema迁移
"""
import os
from typing import Optional
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor
from dbutils.pooled_db import PooledDB

from app.core.config import settings

# =========================================================================
# 连接池
# =========================================================================
_pool: Optional[PooledDB] = None


def _get_pool() -> PooledDB:
    global _pool
    if _pool is None:
        _pool = PooledDB(
            creator=pymysql,
            maxconnections=10,
            mincached=2,
            maxcached=5,
            blocking=True,
            ping=1,
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            database=settings.MYSQL_DATABASE,
            charset="utf8mb4",
            cursorclass=DictCursor,
        )
    return _pool


@contextmanager
def get_conn():
    """获取数据库连接上下文（自动commit/rollback/close）"""
    pool = _get_pool()
    conn = pool.connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# =========================================================================
# Schema
# =========================================================================
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS papers (
    id              VARCHAR(16) PRIMARY KEY,
    title           VARCHAR(500) NOT NULL DEFAULT '',
    filename        VARCHAR(500) NOT NULL DEFAULT '',
    original_filename VARCHAR(500) NOT NULL DEFAULT '',
    status          VARCHAR(32) NOT NULL DEFAULT '待解析',
    upload_time     DATETIME DEFAULT CURRENT_TIMESTAMP,
    file_size       BIGINT DEFAULT 0,
    tags            JSON,
    total_pages     INT DEFAULT NULL,
    favorite        TINYINT(1) DEFAULT 0,
    note            TEXT,
    metadata_json   JSON,
    parse_result_json JSON COMMENT '完整解析结果',
    report_json     JSON COMMENT '研读报告',
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_status (status),
    INDEX idx_upload_time (upload_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chunks (
    id              VARCHAR(32) PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL,
    chunk_index     INT DEFAULT 0,
    text_content    LONGTEXT NOT NULL,
    preview         VARCHAR(200) DEFAULT '',
    section         VARCHAR(300) DEFAULT '',
    embedding       MEDIUMBLOB,
    embedding_dim   INT DEFAULT 768,
    metadata_json   JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_paper_id (paper_id),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS extracted_info (
    paper_id            VARCHAR(16) PRIMARY KEY,
    research_background TEXT,
    research_question   TEXT,
    method              TEXT,
    experiment          TEXT,
    result              TEXT,
    innovation          TEXT,
    limitation          TEXT,
    raw_json            JSON,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS reports (
    paper_id        VARCHAR(16) PRIMARY KEY,
    report_json     JSON NOT NULL,
    version         VARCHAR(16) DEFAULT '3.0',
    generated_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS kg_entities (
    id              VARCHAR(64) PRIMARY KEY,
    name            VARCHAR(200) NOT NULL DEFAULT '',
    entity_type     VARCHAR(32) NOT NULL DEFAULT 'method',
    count_val       INT DEFAULT 1,
    papers_json     JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_type (entity_type),
    INDEX idx_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS kg_relations (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    source_id       VARCHAR(200) NOT NULL,
    target_id       VARCHAR(200) NOT NULL,
    relation_type   VARCHAR(64) NOT NULL DEFAULT '',
    label           VARCHAR(64) NOT NULL DEFAULT '',
    paper_id        VARCHAR(16),
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_source (source_id),
    INDEX idx_target (target_id),
    INDEX idx_paper (paper_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS agent_events (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    paper_id        VARCHAR(16),
    agent_name      VARCHAR(64) NOT NULL DEFAULT '',
    event_type      VARCHAR(32) NOT NULL DEFAULT 'log',
    event_data      JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_paper (paper_id),
    INDEX idx_agent (agent_name),
    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS users (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    username        VARCHAR(64) NOT NULL UNIQUE,
    password_hash   VARCHAR(256) NOT NULL,
    role            VARCHAR(16) NOT NULL DEFAULT 'researcher',
    email           VARCHAR(128) DEFAULT '',
    display_name    VARCHAR(64) DEFAULT '',
    is_active       TINYINT(1) DEFAULT 1,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS annotations (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL,
    page_num        INT DEFAULT 0,
    text            TEXT,
    highlight       TEXT,
    color           VARCHAR(16) DEFAULT '#ffeb3b',
    bbox_json       JSON,
    note            TEXT,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_paper_page (paper_id, page_num),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS bookmarks (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL,
    page_num        INT DEFAULT 0,
    title           VARCHAR(200) DEFAULT '',
    note            TEXT,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_bookmark_paper (paper_id),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS reading_progress (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL UNIQUE,
    user_id         INT,
    current_page    INT DEFAULT 0,
    total_pages     INT DEFAULT 0,
    scroll_position FLOAT DEFAULT 0,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS learning_notes (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL,
    page_num        INT DEFAULT 0,
    content         TEXT,
    tags_json       JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""


def init_db():
    """初始化数据库：建表"""
    with get_conn() as conn:
        cursor = conn.cursor()
        for stmt in SCHEMA_SQL.split(";"):
            stmt = stmt.strip()
            if stmt:
                try:
                    cursor.execute(stmt)
                except Exception as e:
                    print(f"[DB] Schema warning: {e}")
        print("[DB] MySQL schema initialized")
