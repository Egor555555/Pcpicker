from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User, Component, Category, Manufacturer
from app.schemas import ComponentCreate, ComponentUpdate, PriceCreate, ScraperStatus
from app.core.security import get_current_admin_user

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/components", response_model=dict)
def create_component(
    data: ComponentCreate,
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
):
    manufacturer = db.query(Manufacturer).filter(Manufacturer.name == data.manufacturer).first()
    if not manufacturer:
        manufacturer = Manufacturer(name=data.manufacturer)
        db.add(manufacturer)
        db.flush()

    category = db.query(Category).filter(Category.name == data.category).first()
    if not category:
        category = Category(name=data.category)
        db.add(category)
        db.flush()

    existing = db.query(Component).filter(Component.sku == data.sku).first()
    if existing:
        raise HTTPException(status_code=400, detail="Компонент с таким SKU уже существует")

    comp = Component(
        sku=data.sku,
        name=data.name,
        manufacturer_id=manufacturer.id,
        category_id=category.id,
        performance_score=data.performance_score,
    )
    db.add(comp)
    db.flush()

    for char_data in data.characteristics:
        char = db.query(Category).filter().first()
        from app.models import Characteristic as CharModel, ComponentCharacteristic as CCModel
        char_obj = db.query(CharModel).filter(CharModel.name == char_data.name).first()
        if not char_obj:
            char_obj = CharModel(name=char_data.name, unit=char_data.unit)
            db.add(char_obj)
            db.flush()
        db.add(CCModel(
            component_id=comp.id,
            characteristic_id=char_obj.id,
            value=char_data.value,
        ))

    db.commit()
    return {"message": "Компонент создан", "id": comp.id}


@router.patch("/components/{component_id}", response_model=dict)
def update_component(
    component_id: int,
    data: ComponentUpdate,
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
):
    comp = db.query(Component).filter(Component.id == component_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Компонент не найден")

    if data.name is not None:
        comp.name = data.name
    if data.performance_score is not None:
        comp.performance_score = data.performance_score

    db.commit()
    return {"message": "Компонент обновлён"}


@router.post("/prices", response_model=dict)
def add_price(
    data: PriceCreate,
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
):
    from app.models import Price, Store
    from datetime import date

    comp = db.query(Component).filter(Component.sku == data.component_sku).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Компонент не найден")

    store = db.query(Store).filter(Store.name == data.store).first()
    if not store:
        store = Store(name=data.store, url="")
        db.add(store)
        db.flush()

    price = Price(
        component_id=comp.id,
        store_id=store.id,
        price=data.price,
        in_stock=data.in_stock,
        product_url=data.product_url,
        price_date=date.today(),
    )
    db.add(price)
    db.commit()
    return {"message": "Цена добавлена"}


@router.post("/scrape", response_model=ScraperStatus)
def trigger_scrape(
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
):
    from app.services.import_data import run_parsers, read_dns_products, read_regard_products, import_all, clear_data, _resolve_paths
    from datetime import date

    result = {"status": "завершён", "last_run": date.today().isoformat(), "components_updated": 0, "errors": []}

    try:
        run_parsers()
    except Exception as e:
        result["errors"].append(f"Ошибка запуска парсера: {e}")

    dns_path, regard_path = _resolve_paths(None, None)
    dns_products = read_dns_products(dns_path)
    regard_products = read_regard_products(regard_path)

    if not dns_products and not regard_products:
        result["errors"].append("Нет данных от парсеров")
        result["status"] = "ошибка"
        return ScraperStatus(**result)

    try:
        clear_data(db)
        total = import_all(dns_products, regard_products, db)
        result["components_updated"] = total
    except Exception as e:
        db.rollback()
        result["errors"].append(str(e))
        result["status"] = "ошибка"

    return ScraperStatus(**result)
