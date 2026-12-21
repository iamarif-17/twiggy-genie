import json
from app.db import Base, Dish, Restaurant, Session, engine

def seed():
    Base.metadata.create_all(engine)
    with Session.begin() as s:
        for model, file in ((Restaurant, "restaurants"), (Dish, "dishes")):
            with open(f"data/{file}.json") as f:
                for row in json.load(f):
                    s.merge(model(**row))
            s.flush()

if __name__ == "__main__":
    seed()
    print("seeded")
