import json
from sqlalchemy import insert, inspect, select
from app.db import Base, Dish, Restaurant, Session, engine

BATCH = 500

def seed():
    Base.metadata.create_all(engine)
    with Session.begin() as s:
        for model, file in ((Restaurant, "restaurants"), (Dish, "dishes")):
            pk = inspect(model).primary_key[0].key
            existing = set(s.scalars(select(getattr(model, pk))))
            with open(f"data/{file}.json") as f:
                rows = [r for r in json.load(f) if r[pk] not in existing]
            for i in range(0, len(rows), BATCH):
                s.execute(insert(model), rows[i:i + BATCH])
            s.flush()
            print(f"{file}: added {len(rows)}")

if __name__ == "__main__":
    seed()
    print("seeded")
