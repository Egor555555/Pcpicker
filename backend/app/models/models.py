from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, Date, UniqueConstraint
)
from sqlalchemy.orm import relationship
from datetime import datetime

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    builds = relationship("Build", back_populates="user")


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, nullable=True)

    components = relationship("Component", back_populates="category")


class Manufacturer(Base):
    __tablename__ = "manufacturers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    country = Column(String(100), nullable=True)

    components = relationship("Component", back_populates="manufacturer")


class Component(Base):
    __tablename__ = "components"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    manufacturer_id = Column(Integer, ForeignKey("manufacturers.id"), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    performance_score = Column(Float, default=0.0)

    manufacturer = relationship("Manufacturer", back_populates="components")
    category = relationship("Category", back_populates="components")
    characteristics = relationship("ComponentCharacteristic", back_populates="component")
    prices = relationship("Price", back_populates="component")


class Characteristic(Base):
    __tablename__ = "characteristics"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    unit = Column(String(50), nullable=True)

    component_values = relationship("ComponentCharacteristic", back_populates="characteristic")


class ComponentCharacteristic(Base):
    __tablename__ = "component_characteristics"

    id = Column(Integer, primary_key=True, index=True)
    component_id = Column(Integer, ForeignKey("components.id"), nullable=False)
    characteristic_id = Column(Integer, ForeignKey("characteristics.id"), nullable=False)
    value = Column(String(255), nullable=False)

    component = relationship("Component", back_populates="characteristics")
    characteristic = relationship("Characteristic", back_populates="component_values")


class Store(Base):
    __tablename__ = "stores"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    url = Column(String(255), nullable=False)

    prices = relationship("Price", back_populates="store")


class Price(Base):
    __tablename__ = "prices"

    id = Column(Integer, primary_key=True, index=True)
    component_id = Column(Integer, ForeignKey("components.id"), nullable=False)
    store_id = Column(Integer, ForeignKey("stores.id"), nullable=False)
    price_date = Column(Date, nullable=False, default=datetime.utcnow().date)
    price = Column(Float, nullable=False)
    in_stock = Column(Boolean, default=True)
    product_url = Column(String(500), nullable=True)

    component = relationship("Component", back_populates="prices")
    store = relationship("Store", back_populates="prices")

    __table_args__ = (
        UniqueConstraint("component_id", "store_id", "price_date", name="uq_price_component_store_date"),
    )


class Build(Base):
    __tablename__ = "builds"

    id = Column(Integer, primary_key=True, index=True)
    config_number = Column(Integer, nullable=False)
    user_email = Column(String(255), ForeignKey("users.email"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    total_price = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="builds")
    items = relationship("BuildItem", back_populates="build", cascade="all, delete-orphan")


class BuildItem(Base):
    __tablename__ = "build_items"

    id = Column(Integer, primary_key=True, index=True)
    build_id = Column(Integer, ForeignKey("builds.id"), nullable=False)
    component_id = Column(Integer, ForeignKey("components.id"), nullable=False)
    category_name = Column(String(100), nullable=False)

    build = relationship("Build", back_populates="items")
    component = relationship("Component")
