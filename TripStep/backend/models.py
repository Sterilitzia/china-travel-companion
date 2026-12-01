from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

Payment = Literal['alipay', 'wechat', 'card', 'cash']
Scenario = Literal['food', 'ticket', 'transport']

class Profile(BaseModel):
    model_config = ConfigDict(extra='forbid')
    language: Literal['en','zh','es','hi','ar','pt','fr','ru','ja','ko'] = 'en'
    city: str = Field(default='Shanghai', max_length=80)
    budget: float = Field(default=60, gt=0, le=100000)
    time_limit: int = Field(default=45, gt=0, le=1440)
    guests: int = Field(default=1, ge=1, le=20)
    allergies: list[str] = Field(default_factory=list, max_length=15)
    dietary: list[str] = Field(default_factory=list, max_length=15)
    payments: list[Payment] = Field(default_factory=lambda:['alipay','cash'])
    cash: float = Field(default=60, ge=0, le=100000)
    passport: bool = True
    step_free: bool = False

class MenuItem(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(gt=0, le=100000)

class TaskInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=4000)
    profile_id: str | None = None
    profile: Profile = Field(default_factory=Profile)
    scenario: Scenario | None = None
    use_llm: bool = False
    menu_items: list[MenuItem] = Field(default_factory=list, max_length=60)
    modality: Literal['text','voice','image'] = 'text'
    constraints_confirmed: bool = False

class EventInput(BaseModel):
    action: Literal['verify','confirm','execute','payment_failed','reconcile','sold_out','delayed','result','cancel']
    version: int = Field(ge=1)
    request_id: str = Field(min_length=8,max_length=80)
    candidate_id: str | None = None
    outcome: Literal['success','failure'] | None = None
    evidence: str = Field(default='',max_length=1000)
    amount: float | None = Field(default=None,ge=0,le=100000)
    delay_minutes: int = Field(default=10,ge=1,le=1440)
    merchant_confirmed: bool = False
    payment: Payment | None = None
    charge_status: Literal['unknown','not_charged','refunded'] = 'unknown'
