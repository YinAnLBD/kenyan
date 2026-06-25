"""
启动入口
用法:
    python run.py
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
"""
import os
import sys
import uvicorn

if __name__ == "__main__":
    # 确保当前目录在路径中
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, backend_dir)

    print("=" * 60)
    print("  科研文献智能解析与知识服务系统 v5.0.0")
    print("=" * 60)
    print(f"  后端目录: {backend_dir}")
    print(f"  API文档:  http://localhost:8000/docs")
    print(f"  前端页面: http://localhost:8000")
    print("=" * 60)

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
