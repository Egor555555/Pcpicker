from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List
from datetime import datetime, date


# Схемы аутентификации
class UserRegister(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(..., min_length=8)

    @validator("full_name")
    def name_not_empty(cls, v):
        if not v.strip():
            raise ValueError("ФИО не может быть пустым")
        return v.strip()


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    is_admin: bool
    created_at: datetime

    class Config:
        from_attributes = True


# Схемы компонентов
class CharacteristicValue(BaseModel):
    name: str
    value: str
    unit: Optional[str] = None


class PriceInfo(BaseModel):
    store: str
    price: float
    in_stock: bool
    product_url: Optional[str] = None
    price_date: date


class ComponentDetail(BaseModel):
    id: int
    sku: str
    name: str
    category: str
    manufacturer: str
    performance_score: float
    characteristics: List[CharacteristicValue]
    prices: List[PriceInfo]

    class Config:
        from_attributes = True


class ComponentSummary(BaseModel):
    id: int
    sku: str
    name: str
    category: str
    manufacturer: str
    best_price: float
    in_stock: bool
    product_url: Optional[str] = None
    key_characteristics: List[CharacteristicValue]

    class Config:
        from_attributes = True


# Схемы генерации конфигурации
class ConfigPreferences(BaseModel):
    cpu_manufacturer: Optional[str] = None  # "Intel", "AMD" или None
    storage_type: Optional[str] = None  # "SSD", "HDD", "both" или None
    rgb_lighting: bool = False
    wifi_motherboard: bool = False


class ConfigRequest(BaseModel):
    purpose: str  # "office", "gaming", "graphics", "development", "universal"
    budget: float = Field(..., gt=0)
    preferences: Optional[ConfigPreferences] = None

    @validator("purpose")
    def validate_purpose(cls, v):
        allowed = {"office", "gaming", "graphics", "development", "universal"}
        if v not in allowed:
                raise ValueError(f"Назначение должно быть одним из: {', '.join(allowed)}")
        return v


class ConfigComponent(BaseModel):
    id: int
    category: str
    name: str
    sku: str
    manufacturer: str
    price: float
    store: str
    product_url: Optional[str] = None
    key_characteristics: List[CharacteristicValue]


class CompatibilityIssue(BaseModel):
    severity: str  # "error", "warning"
    message: str
    components: List[str]


class ConfigResponse(BaseModel):
    components: List[ConfigComponent]
    total_price: float
    budget: float
    budget_percentage: float
    compatibility_issues: List[CompatibilityIssue]
    is_compatible: bool


# Схемы сборок
class BuildCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    components: List[int]  # ID компонентов


class BuildItemResponse(BaseModel):
    category: str
    component: ComponentSummary

    class Config:
        from_attributes = True


class BuildResponse(BaseModel):
    id: int
    config_number: int
    name: str
    description: Optional[str] = None
    total_price: float
    created_at: datetime
    items: List[BuildItemResponse]

    class Config:
        from_attributes = True


class BuildSummary(BaseModel):
    id: int
    config_number: int
    name: str
    total_price: float
    created_at: datetime
    component_tags: List[str]

    class Config:
        from_attributes = True


# Схемы администратора
class ComponentCreate(BaseModel):
    sku: str
    name: str
    manufacturer: str
    category: str
    performance_score: float = 0.0
    characteristics: List[CharacteristicValue]


class ComponentUpdate(BaseModel):
    name: Optional[str] = None
    performance_score: Optional[float] = None


class PriceCreate(BaseModel):
    component_sku: str
    store: str
    price: float
    in_stock: bool = True
    product_url: Optional[str] = None


class ScraperStatus(BaseModel):
    status: str
    last_run: Optional[datetime] = None
    components_updated: int = 0
    errors: List[str] = []
