import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from backend import models, schemas, crawler, crud, database, config
from backend.database import Base, engine

print("All modules imported OK")
print(f"Models: {[x for x in dir(models) if x[0].isupper()]}")
print(f"Schemas: {[x for x in dir(schemas) if x[0].isupper()]}")
crawler_methods = [x for x in dir(crawler.XianyuCrawler) if not x.startswith("_")]
print(f"Crawler methods: {crawler_methods}")
print(f"DB URL: {config.settings.DATABASE_URL}")

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
print("Tables recreated OK")
