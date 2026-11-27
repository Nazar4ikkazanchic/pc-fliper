from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class SettingsModel(BaseModel):
    model_config = ConfigDict(extra='forbid')
    capital_start: float = Field(ge=0, le=1e9)
    capital_goal: float = Field(ge=0, le=1e9)
    gold_threshold: float = Field(ge=0, le=10)
    sound_enabled: bool
    telegram_token: str = Field(max_length=200)
    telegram_chat_id: str = Field(max_length=100)
    ai_provider: Literal['groq','gemini','openrouter','nvidia','custom']
    ai_api_key: str = Field(max_length=1000)
    ai_model: str = Field(min_length=1,max_length=150)
    ai_base_url: str = Field(max_length=300)
    ai_rpm: int = Field(ge=1,le=600)
    ai_batch_size: int = Field(ge=1,le=10)
    scan_min_listings: int = Field(ge=50,le=300)
    scan_profile: Literal['careful','balanced','fast']
    scan_price_min: float = Field(ge=0,le=1e7)
    scan_price_max: float = Field(ge=0,le=1e7)
    scan_delivery_only: bool
    scan_region: str = Field(max_length=100)
    market_price_min: float = Field(ge=0,le=1e7)
    market_price_max: float = Field(ge=0,le=1e7)
    market_schedule_enabled: bool
    market_schedule_hour: int = Field(ge=0,le=23)
    market_min_listings: int = Field(ge=50,le=300)
    market_last_run: str = Field(max_length=40)
    store_lookup_enabled: bool
    scan_browser: bool
    sale_commission_pct: float = Field(ge=0,le=30)
    sale_commission_fixed: float = Field(ge=0,le=10000)
    delivery_cost: float = Field(ge=0,le=10000)
    consumables_cost: float = Field(ge=0,le=10000)
    promo_budget: float = Field(ge=0,le=100000)
    stopwords: list[str] = Field(max_length=200)
    hide_risky: bool

class PartModel(BaseModel):
    model_config=ConfigDict(extra='allow')
    slot: str = Field(max_length=50)
    name: str = Field(min_length=1,max_length=500)
    price: float = Field(ge=0,le=1e7)
    seller: str = ''
    is_new: bool = False
    listing_id: int | None = None
    url: str = ''
    bundle_items: list[str] = Field(default_factory=list,max_length=12)

class CostModel(BaseModel):
    name: str = Field(min_length=1,max_length=200)
    amount: float = Field(ge=0,le=1e8)
    kind: Literal['part','delivery','fee','misc'] = 'misc'
