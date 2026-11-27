"""Database tables + API schemas.

HACKATHON TIP: `Item` is a placeholder. When the topic is announced, rename it
to your main entity (Event, Report, Recipe, Listing...) and add fields.
Keep the Create / Read / Update pattern so routers stay simple.
"""

from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------- Users ----------
class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    name: str
    password_hash: str
    created_at: datetime = Field(default_factory=utcnow)


class UserCreate(SQLModel):
    email: str
    name: str
    password: str


class UserRead(SQLModel):
    id: int
    email: str
    name: str


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


# ---------- Main entity (rename me!) ----------
class ItemBase(SQLModel):
    title: str
    description: str = ""
    category: str = Field(default="general", index=True)
    done: bool = False


class Item(ItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)


class ItemCreate(ItemBase):
    pass


class ItemUpdate(SQLModel):
    title: str | None = None
    description: str | None = None
    category: str | None = None
    done: bool | None = None


class ItemRead(ItemBase):
    id: int
    owner_id: int
    created_at: datetime
