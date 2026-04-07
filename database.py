import os
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker

# 定義資料庫檔案路徑，存放在專案根目錄
DB_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitor.db")
DATABASE_URL = f"sqlite:///{DB_FILE_PATH}"

# 建立 SQLAlchemy 引擎
# check_same_thread=False 允許在多個執行緒中共享同一個 SQLite 連線（Streamlit 和背景監控執行緒）
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

# 宣告基底模型
Base = declarative_base()

# -----------------------------------------------------------------------------
# 資料表定義
# -----------------------------------------------------------------------------

class ProcessInfo(Base):
    """
    紀錄曾被監控過的進程基本資訊。
    """
    __tablename__ = "processes"

    pid = Column(Integer, primary_key=True, index=True, autoincrement=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class ResourceLog(Base):
    """
    核心時序數據表：記錄各時間點擷取到的資源指標。
    """
    __tablename__ = "resource_logs"

    id = Column(Integer, primary_key=True, index=True)
    pid = Column(Integer, index=True, nullable=False)
    cpu_usage = Column(Float, default=0.0)             # CPU 使用率 (%)
    ram_private = Column(Float, default=0.0)           # Private Bytes (MB)
    ram_working_set = Column(Float, default=0.0)       # Working Set (MB)
    gpu_usage = Column(Float, nullable=True)           # GPU 使用率 (%)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

# -----------------------------------------------------------------------------
# 資料庫初始化與連線管理
# -----------------------------------------------------------------------------

# 建立 Session 工廠
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    """
    初始化資料庫。如果資料表不存在則建立它們。
    這通常會在應用程式啟動時呼叫。
    """
    Base.metadata.create_all(bind=engine)
    print(f"資料庫初始化完成: {DB_FILE_PATH}")

def get_db_session():
    """
    取得一個資料庫連線的 Session。
    呼叫者負責在使用完畢後關閉 (session.close())。
    """
    return SessionLocal()

# 如果直接執行此檔案，則進行測試初始化
if __name__ == "__main__":
    init_db()
    print("資料庫連線測試成功。")
