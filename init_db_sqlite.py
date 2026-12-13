"""Initialize SQLite database: create tables + seed categories and campuses."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Patch database.py to work with SQLite
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from backend.config import settings

# Override engine for SQLite
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(settings.DATABASE_URL, connect_args=connect_args)

# Enable foreign keys for SQLite
@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    if settings.DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

from backend import models
from backend.models import Base

print(f"Creating tables for DB: {settings.DATABASE_URL}")
Base.metadata.create_all(bind=engine)
print("Tables created!")

# Seed data
db = SessionLocal()

# --- Seed Campuses ---
existing_campuses = {c.name for c in db.query(models.Campus).all()}
campuses_to_add = ["主校区", "东校区", "西校区", "新校区"]
for name in campuses_to_add:
    if name not in existing_campuses:
        db.add(models.Campus(name=name))
        print(f"  Added campus: {name}")

# --- Seed Categories ---
existing_categories = {c.name for c in db.query(models.Category).all()}
categories_to_add = [
    "电子产品", "教科书", "日用品", "衣物配饰",
    "运动户外", "美妆护肤", "食品饮料", "其他",
]
for name in categories_to_add:
    if name not in existing_categories:
        db.add(models.Category(name=name))
        print(f"  Added category: {name}")

db.commit()

print("\n=== Seed data ready! ===")
print(f"Campuses: {[c.name for c in db.query(models.Campus).all()]}")
print(f"Categories: {[c.name for c in db.query(models.Category).all()]}")

# Create demo user
from backend import security
demo_email = "demo@campus.edu"
demo_user = db.query(models.User).filter(models.User.email == demo_email).first()
if not demo_user:
    demo_user = models.User(
        email=demo_email,
        username="demo_user",
        hashed_password=security.get_password_hash("demo123456"),
        success_trades=0,
    )
    db.add(demo_user)
    db.commit()
    db.refresh(demo_user)
    print(f"\nDemo user created: {demo_email} / demo123456")

db.close()
print("\n✅ Database initialization complete!")
