"""Contoh CRUD in-memory untuk daftar barang; ganti penyimpanannya dengan basis data sungguhan."""

from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

router = APIRouter(tags=["items"])


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    price: int = Field(ge=0)


class Item(ItemIn):
    id: UUID


@router.get("", response_model=list[Item])
def list_items(request: Request) -> list[Item]:
    return list(request.app.state.items.values())


@router.post("", response_model=Item, status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemIn, request: Request) -> Item:
    item = Item(id=uuid4(), **payload.model_dump())
    request.app.state.items[item.id] = item
    return item


@router.get("/{item_id}", response_model=Item)
def get_item(item_id: UUID, request: Request) -> Item:
    item = request.app.state.items.get(item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Barang tidak ditemukan")
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: UUID, request: Request) -> None:
    if request.app.state.items.pop(item_id, None) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Barang tidak ditemukan")
