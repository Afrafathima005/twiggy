from decimal import Decimal
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str = Field(default="Twiggy user", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ProfileIn(BaseModel):
    display_name: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = None
    address: str | None = None
    budget: Decimal | None = Field(default=None, ge=0)


class EvalTokenIn(BaseModel):
    diet: str = "veg"
    allergens: list[str] = []
    city: str = "Bengaluru"
    budget: Decimal = Field(default=Decimal("500"), ge=0)


class CartAddIn(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class CartQuantityIn(BaseModel):
    quantity: int = Field(ge=1, le=20)


class CheckoutIn(BaseModel):
    confirmation_id: str


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[dict] = []


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)
