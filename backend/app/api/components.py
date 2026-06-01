from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional, List

from app.core.database import get_db
from app.models import Component, Price, Store, Category, Manufacturer, ComponentCharacteristic, Characteristic
from app.schemas import ComponentDetail, ComponentSummary, CharacteristicValue, PriceInfo

router = APIRouter(prefix="/api/components", tags=["components"])


@router.get("", response_model=List[ComponentSummary])
def list_components(
    category: Optional[str] = Query(None),
    min_price: Optional[float] = Query(None),
    max_price: Optional[float] = Query(None),
    store: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(Component)

    if category:
        query = query.join(Component.category).filter(Category.name.ilike(f"%{category}%"))

    components = query.all()

    results = []
    for comp in components:
        prices = [p for p in comp.prices if p.in_stock]
        if not prices:
            continue

        if store:
            prices = [p for p in prices if p.store.name.lower() == store.lower()]
            if not prices:
                continue

        if min_price is not None:
            prices = [p for p in prices if p.price >= min_price]
        if max_price is not None:
            prices = [p for p in prices if p.price <= max_price]

        if not prices:
            continue

        best_price = min(prices, key=lambda p: p.price)

        key_chars = []
        for cc in comp.characteristics[:4]:
            key_chars.append(CharacteristicValue(
                name=cc.characteristic.name,
                value=cc.value,
                unit=cc.characteristic.unit,
            ))

        results.append(ComponentSummary(
            id=comp.id,
            sku=comp.sku,
            name=comp.name,
            category=comp.category.name,
            manufacturer=comp.manufacturer.name,
            best_price=best_price.price,
            in_stock=best_price.in_stock,
            key_characteristics=key_chars,
        ))

    return results


@router.get("/{component_id}", response_model=ComponentDetail)
def get_component(component_id: int, db: Session = Depends(get_db)):
    comp = db.query(Component).filter(Component.id == component_id).first()
    if not comp:
        raise HTTPException(status_code=404,         detail="Компонент не найден")

    characteristics = []
    for cc in comp.characteristics:
        characteristics.append(CharacteristicValue(
            name=cc.characteristic.name,
            value=cc.value,
            unit=cc.characteristic.unit,
        ))

    prices = []
    for p in comp.prices:
        prices.append(PriceInfo(
            store=p.store.name,
            price=p.price,
            in_stock=p.in_stock,
            product_url=p.product_url,
            price_date=p.price_date,
        ))

    return ComponentDetail(
        id=comp.id,
        sku=comp.sku,
        name=comp.name,
        category=comp.category.name,
        manufacturer=comp.manufacturer.name,
        performance_score=comp.performance_score,
        characteristics=characteristics,
        prices=prices,
    )
