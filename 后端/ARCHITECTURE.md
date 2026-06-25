# 科研文献智能解析与知识服务系统 v5.0

## 架构概览

```
后端/
├── run.py                       # 启动入口
├── app/                         # 应用程序主包
│   ├── main.py                  # FastAPI 应用工厂（薄启动文件 ~140行）
│   │
│   ├── api/                     # 层1: 路由层（薄控制器，只做参数校验和响应）
│   │   ├── deps.py              #   FastAPI依赖注入（get_current_user / require_admin）
│   │   ├── auth.py              #   /auth/login, /auth/register, /auth/me
│   │   ├── papers.py            #   /upload, /documents, /papers/{id}/pdf
│   │   ├── parsing.py           #   /parse/{id}, /parse/{id}/status, /parse/{id}/events
│   │   ├── report.py            #   /report/{id}, /report/{id}/export
│   │   ├── qa.py                #   /qa, /qa/stream
│   │   ├── compare.py           #   /compare
│   │   ├── annotations.py       #   /documents/{id}/annotations, bookmarks, progress, notes
│   │   ├── graph.py             #   /graph, /graph/entity/{name}, /graph/type/{type}
│   │   └── admin.py             #   /admin/users, /admin/data/export
│   │
│   ├── core/                    # 层2: 基础设施层
│   │   ├── config.py            #   Settings 单例（路径/密钥/常量统一管理）
│   │   ├── database.py          #   MySQL 连接池 + Schema 迁移
│   │   └── security.py          #   JWT 签发/验证 + 密码哈希
│   │
│   ├── models/                  # 层3: Pydantic 数据模型
│   │   ├── paper.py             #   PaperResponse, TagsRequest, NoteRequest...
│   │   ├── user.py              #   LoginRequest, RegisterRequest, UserUpdateRequest
│   │   ├── report.py            #   QuestionRequest, ExportRequest
│   │   └── common.py            #   通用响应模型
│   │
│   ├── repositories/            # 层4: 数据访问层（MySQL优先 + JSON自动兜底）
│   │   ├── base.py              #   BaseRepository: 双写策略模板
│   │   ├── paper_repo.py        #   PaperRepository
│   │   ├── extracted_repo.py    #   ExtractedInfoRepository
│   │   ├── report_repo.py       #   ReportRepository
│   │   ├── chunk_repo.py        #   ChunkRepository (含向量存储)
│   │   ├── kg_repo.py           #   KGRepository (知识图谱)
│   │   └── user_repo.py         #   UserRepository
│   │
│   ├── services/                # 层5: 业务逻辑层（编排多个repository）
│   │   ├── paper_service.py     #   上传 → 解析 → 入库 全流程
│   │   ├── report_service.py    #   报告生成 → 结构化 → 降级 → 导出
│   │   ├── qa_service.py        #   RAG问答：检索 → LLM → 返回
│   │   └── graph_service.py     #   知识图谱构建与查询
│   │
│   ├── agents/                  # 层6: 多Agent协作系统
│   │   ├── bus.py               #   MessageBus: Agent间消息总线
│   │   ├── blackboard.py        #   SharedBlackboard: 共享状态
│   │   ├── base.py              #   BaseAgent: Agent基类
│   │   ├── parse_agent.py       #   PaperParseAgent: PDF解析
│   │   ├── extract_agent.py     #   InfoExtractionAgent: 信息抽取
│   │   ├── qa_agent.py          #   QAAgent: 智能问答
│   │   ├── summary_agent.py     #   KnowledgeBaseAgent: 知识库构建
│   │   ├── review_agent.py      #   ReportAgent: 报告生成
│   │   └── orchestrator.py      #   Orchestrator: 动态编排器
│   │
│   ├── llm/                     # 层7: LLM抽象层
│   │   ├── client.py            #   LLMClient: DeepSeek→Qwen 自动回退
│   │   └── prompts/             #   Prompt 模板
│   │       ├── extract_info.py
│   │       ├── qa_prompt.py
│   │       └── summary_prompt.py
│   │
│   └── vectordb/               # 层8: 向量存储与检索
│       ├── chunker.py           #   TextChunker: 语义分块
│       ├── store.py             #   MySQLVectorStore: BGE Embedding + MySQL
│       └── retriever.py         #   VectorRetriever: 检索封装
│
├── parsers/                     # 文档解析（独立工具模块）
│   └── pdf_parser.py            #   PDFParser (PyMuPDF + pdfplumber)
│
├── data/                        # 运行时数据
│   ├── papers_db.json           #   JSON兜底存储
│   ├── uploads/                 #   上传的PDF
│   └── exports/                 #   导出文件
│
├── .env                         # 环境变量
└── requirements.txt             # Python依赖
```

## 核心设计决策

### 1. Repository层：MySQL优先 + JSON自动兜底

所有数据访问继承 `BaseRepository`，自动获得双写能力：
- MySQL可用时读写MySQL
- MySQL不可用时自动回退JSON
- 无需每个端点手写 try/except

```python
class BaseRepository:
    def find_all(self):  # MySQL优先，JSON兜底
    def insert(self, entity):  # MySQL+JSON双写
    def update(self, id, fields):  # MySQL+JSON双写
    def delete(self, id):  # MySQL+JSON双删
```

### 2. Service层：业务逻辑编排

路由层变成薄薄一层：
```python
# app/api/papers.py
@router.post("/upload")
async def upload_pdf(file):
    return await PaperService().upload(file)
```

### 3. LLM层：统一抽象

所有LLM调用通过 `LLMClient`：
```python
client = LLMClient()
answer = client.chat(system="...", user="...")  # DeepSeek → Qwen 自动回退
extracted = client.extract(text, title="...")   # 结构化提取
```

### 4. 多Agent系统：消息驱动协作

```
ParseAgent → 解析PDF → 写入黑板
ExtractAgent → 提取信息 → 请求QA评审
KBAgent → 分块向量化 → 存入MySQL
ReportAgent → 生成报告 → 广播完成
```

## 启动方式

```bash
cd 后端

# 方式1: 直接运行
python run.py

# 方式2: uvicorn
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

访问:
- 前端页面: http://localhost:8000
- API文档: http://localhost:8000/docs
- 健康检查: http://localhost:8000/health

## 从旧版迁移

旧文件保留在 `后端/` 根目录作为备份：
- `main.py` → `app/main.py` + `app/api/*.py`
- `database.py` → `app/core/database.py` + `app/repositories/*.py`
- `agent_workflow.py` → `app/agents/*.py`
- `rag_engine.py` → `app/services/qa_service.py` + `app/llm/client.py`
- `knowledge_base.py` → `app/vectordb/*.py`
- `auth.py` → `app/core/security.py` + `app/api/deps.py`
- `pdf_parser.py` → `parsers/pdf_parser.py`
- `knowledge_graph.py` → `app/services/graph_service.py`
