"""Fill the database with demo data so the app never looks empty in front of judges.
Run:  python seed.py      (login: demo@liberhack.dev / demo1234)"""

from sqlmodel import Session, select

from app.auth import hash_password
from app.db import engine, init_db
from app.models import Item, User

DEMO_ITEMS = [
    ("First demo item", "Replace these with realistic data for your topic.", "general"),
    ("Second demo item", "Judges trust apps that look used.", "important"),
    ("Third demo item", "Aim for 10-20 believable records.", "general"),
]


def main():
    init_db()
    with Session(engine) as s:
        user = s.exec(select(User).where(User.email == "demo@liberhack.dev")).first()
        if not user:
            user = User(email="demo@liberhack.dev", name="Demo User", password_hash=hash_password("demo1234"))
            s.add(user)
            s.commit()
            s.refresh(user)
        if not s.exec(select(Item).where(Item.owner_id == user.id)).first():
            for title, desc, cat in DEMO_ITEMS:
                s.add(Item(title=title, description=desc, category=cat, owner_id=user.id))
            s.commit()
    print("Seeded. Login: demo@liberhack.dev / demo1234")


if __name__ == "__main__":
    main()
