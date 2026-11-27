from pydantic import BaseModel, Field, ConfigDict
from typing import Literal

class Analysis(BaseModel):
    model_config=ConfigDict(extra='ignore')
    detected_category: Literal['GPU','CPU','Материнські плати','Комплекти','RAM','SSD','Блоки живлення','Корпуси','Охолодження','Інше']
    normalized_model: str=Field(min_length=1,max_length=200)
    is_bundle: bool
    bundle_items: list[str]=Field(default_factory=list,max_length=12)
    bundle_separate_value: float=Field(default=0,ge=0,le=1e7)
    condition_analysis: str=Field(max_length=2000)
    red_flags: list[str]=Field(default_factory=list,max_length=20)
    green_flags: list[str]=Field(default_factory=list,max_length=20)
    score_breakdown: dict[str,float]
    score: float=Field(ge=0,le=10)
    ai_summary: str=Field(max_length=2000)
    target_bargain_price: float=Field(ge=0,le=1e7)
    def normalized(self):
        limits={'price':4,'condition':2.5,'seller':2,'liquidity':1.5}
        if set(self.score_breakdown)!=set(limits): raise ValueError('Неповний score_breakdown')
        self.score_breakdown={k:max(0,min(v,float(self.score_breakdown[k]))) for k,v in limits.items()}
        self.score=round(sum(self.score_breakdown.values()),1)
        return self

class PCConfig(BaseModel):
    model_config=ConfigDict(extra='forbid')
    gpu: str=Field(default='',max_length=120)
    cpu: str=Field(default='',max_length=120)
    platform: Literal['AM4','Xeon','Intel','AM5','Інше']='Інше'
    ram: str=Field(default='',max_length=60)
    ssd: str=Field(default='',max_length=60)
    rgb_case: bool=False
