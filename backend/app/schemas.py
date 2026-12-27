from pydantic import BaseModel, Field
from typing import Literal
class EvalTokenRequest(BaseModel):
    diet: Literal['veg','jain','eggetarian','nonveg']='nonveg'
    allergens: list[str]=Field(default_factory=list)
    city: str
    budget: int=Field(default=500,ge=1,le=100000)
class SignupRequest(BaseModel):
    email: str
    password: str=Field(min_length=8)
    city: str
    diet: Literal['veg','jain','eggetarian','nonveg']='nonveg'
    allergens: list[str]=Field(default_factory=list)
    address: str|None=None
    latitude: float|None=None
    longitude: float|None=None
    default_budget: int=500
class LoginRequest(BaseModel): email:str; password:str
class ProfileUpdate(BaseModel):
    diet: Literal['veg','jain','eggetarian','nonveg']|None=None
    allergens: list[str]|None=None
    city: str|None=None
    address: str|None=None
    latitude: float|None=None
    longitude: float|None=None
    default_budget: int|None=Field(default=None,ge=1)
class AddCartRequest(BaseModel): dish_id:str; quantity:int=Field(default=1,ge=1,le=50)
class PreviewRequest(BaseModel): pass
class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_approval_id: str | None = None


class HighValueApprovalRequest(BaseModel):
    confirmation_id: str