from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models import User, Build, BuildItem, Component
from app.schemas import BuildCreate, BuildResponse, BuildSummary, BuildItemResponse, ComponentSummary, CharacteristicValue
from app.core.security import get_current_user

router = APIRouter(prefix="/api/builds", tags=["builds"])


@router.get("", response_model=list[BuildSummary])
def list_builds(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    builds = (
        db.query(Build)
        .options(joinedload(Build.items).joinedload(BuildItem.component))
        .filter(Build.user_email == current_user.email)
        .order_by(Build.created_at.desc())
        .all()
    )

    results = []
    for build in builds:
        tags = []
        for item in build.items:
            tags.append(f"{item.category_name}: {item.component.name}")
        results.append(BuildSummary(
            id=build.id,
            config_number=build.config_number,
            name=build.name,
            total_price=build.total_price,
            created_at=build.created_at,
            component_tags=tags,
        ))
    return results


@router.post("", response_model=BuildResponse, status_code=status.HTTP_201_CREATED)
def create_build(
    build_data: BuildCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    max_config = db.query(Build).filter(Build.user_email == current_user.email).count()
    config_number = max_config + 1

    total_price = 0.0
    items = []
    for comp_id in build_data.components:
        comp = (
            db.query(Component)
            .options(joinedload(Component.prices))
            .filter(Component.id == comp_id)
            .first()
        )
        if comp:
            in_stock_prices = [p.price for p in comp.prices if p.in_stock]
            best_price = min(in_stock_prices) if in_stock_prices else 0
            total_price += best_price
            items.append(BuildItem(
                component_id=comp.id,
                category_name=comp.category.name,
            ))

    build = Build(
        config_number=config_number,
        user_email=current_user.email,
        name=build_data.name,
        description=build_data.description,
        total_price=total_price,
    )
    build.items = items

    db.add(build)
    db.commit()
    db.refresh(build)

    return _build_to_response(build)


@router.get("/{build_id}", response_model=BuildResponse)
def get_build(
    build_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    build = (
        db.query(Build)
        .options(joinedload(Build.items).joinedload(BuildItem.component))
        .filter(Build.id == build_id, Build.user_email == current_user.email)
        .first()
    )
    if not build:
        raise HTTPException(status_code=404,             detail="Сборка не найдена")
    return _build_to_response(build)


@router.delete("/{build_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_build(
    build_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    build = db.query(Build).filter(Build.id == build_id, Build.user_email == current_user.email).first()
    if not build:
        raise HTTPException(status_code=404,             detail="Сборка не найдена")

    db.delete(build)
    db.commit()


def _build_to_response(build: Build) -> BuildResponse:
    items = []
    for item in build.items:
        comp = item.component
        key_chars = []
        for cc in comp.characteristics[:4]:
            key_chars.append(CharacteristicValue(
                name=cc.characteristic.name,
                value=cc.value,
                unit=cc.characteristic.unit,
            ))
        in_stock_prices = [p for p in comp.prices if p.in_stock]
        best_price = min(p.price for p in in_stock_prices) if in_stock_prices else 0
        best_url = ""
        if in_stock_prices:
            best_price_obj = min(in_stock_prices, key=lambda p: p.price)
            best_url = best_price_obj.product_url or ""
        items.append(BuildItemResponse(
            category=item.category_name,
            component=ComponentSummary(
                id=comp.id,
                sku=comp.sku,
                name=comp.name,
                category=comp.category.name,
                manufacturer=comp.manufacturer.name,
                best_price=best_price,
                in_stock=True,
                product_url=best_url or None,
                key_characteristics=key_chars,
            ),
        ))

    return BuildResponse(
        id=build.id,
        config_number=build.config_number,
        name=build.name,
        description=build.description,
        total_price=build.total_price,
        created_at=build.created_at,
        items=items,
    )
