from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from .config import settings  

SQLALCHEMY_DATABASE_URL = settings.DATABASE_URL

_connect_args = {}
_is_sqlite = SQLALCHEMY_DATABASE_URL.startswith("sqlite")
if _is_sqlite:
    _connect_args["check_same_thread"] = False

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=not _is_sqlite,
    connect_args=_connect_args,
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def ensure_preview_columns():
    """SQLite 不支持 ALTER TABLE ADD COLUMN IF NOT EXISTS，
    启动时检查 preview_sessions 表并补全新增列（幂等）。"""
    if not _is_sqlite:
        return
    with engine.connect() as conn:
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(preview_sessions)").fetchall()}
        adds = []
        if "market_price_min" not in cols:
            adds.append("ADD COLUMN market_price_min FLOAT")
        if "market_price_max" not in cols:
            adds.append("ADD COLUMN market_price_max FLOAT")
        if "num_found" not in cols:
            adds.append("ADD COLUMN num_found INTEGER")
        for a in adds:
            conn.exec_driver_sql(f"ALTER TABLE preview_sessions {a}")
        if adds:
            conn.commit()
            print(f"[db] preview_sessions 补列: {[a.split()[-1] for a in adds]}")

def ensure_product_columns():
    """给 products 表补全卖家画像列（幂等）：review_count / good_rate / is_fish_shop。"""
    if not _is_sqlite:
        return
    with engine.connect() as conn:
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(products)").fetchall()}
        adds = []
        if "review_count" not in cols:
            adds.append("ADD COLUMN review_count INTEGER")
        if "good_rate" not in cols:
            adds.append("ADD COLUMN good_rate FLOAT")
        if "is_fish_shop" not in cols:
            adds.append("ADD COLUMN is_fish_shop BOOLEAN DEFAULT 0")
        for a in adds:
            conn.exec_driver_sql(f"ALTER TABLE products {a}")
        if adds:
            conn.commit()
            print(f"[db] products 补列: {[a.split()[-1] for a in adds]}")
