"""CRUD for the main entity. Copy this file to add a new resource:
rename Item -> YourThing, change the prefix, include the router in main.py."""

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..auth import get_current_user
from ..db import get_session
from ..models import Item, ItemCreate, ItemRead, ItemUpdate, User

router = APIRouter(prefix="/api/items", tags=["items"])


def _get_owned(item_id: int, user: User, session: Session) -> Item:
    item = session.get(Item, item_id)
    if not item or item.owner_id != user.id:
        raise HTTPException(404, "Item not found")
    return item


@router.get("", response_model=list[ItemRead])
def list_items(
    q: str | None = None,
    category: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    stmt = select(Item).where(Item.owner_id == user.id)
    if category:
        stmt = stmt.where(Item.category == category)
    if q:
        stmt = stmt.where(Item.title.contains(q))
    return session.exec(stmt.order_by(Item.created_at.desc())).all()


@router.post("", response_model=ItemRead, status_code=201)
def create_item(data: ItemCreate, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    item = Item(**data.model_dump(), owner_id=user.id)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return _get_owned(item_id, user, session)


@router.patch("/{item_id}", response_model=ItemRead)
def update_item(
    item_id: int, data: ItemUpdate, user: User = Depends(get_current_user), session: Session = Depends(get_session)
):
    item = _get_owned(item_id, user, session)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    session.delete(_get_owned(item_id, user, session))
    session.commit()
