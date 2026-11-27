import pytest
from app.ai import heuristic_analyze, heuristic_pc, normalize_model, ai
from app.builder import cpu_socket, mb_socket, flatten_parts, check_compatibility, compute_financials, auto_build
from app.db import all_settings, set_setting
from app.models import Listing, StorePrice, PcListing, Build
from app.demo import seed_demo

async def test_auth_and_secret_mask(client):
    assert (await client.get('/api/health')).status_code==200
    assert (await client.get('/api/settings',headers={'x-access-token':'wrong'})).status_code==401
    data=await all_settings();data['ai_api_key']='secret-key';data['telegram_token']='secret-tg'
    r=await client.put('/api/settings',json={'data':data});assert r.status_code==200
    assert r.json()['ai_api_key']=='__SAVED_SECRET__'
    assert 'secret-key' not in (await client.get('/api/settings')).text
    assert (await client.put('/api/settings',json={'data':r.json()})).status_code==200
    assert await client.get('/api/settings')
    from app.db import get_setting
    assert await get_setting('ai_api_key')=='secret-key'
    await set_setting('ai_api_key','');await set_setting('telegram_token','')

async def test_settings_validation(client):
    s=await all_settings();s['ai_rpm']=0
    assert (await client.put('/api/settings',json={'data':s})).status_code==422
    s=await all_settings();s['unknown']=True
    assert (await client.put('/api/settings',json={'data':s})).status_code==422

async def test_origin_and_login(client):
    r=await client.post('/api/auth/login',json={'token':'test-access-token-123456'},headers={'Origin':'https://evil.example'})
    assert r.status_code==403
    r=await client.post('/api/auth/login',json={'token':'wrong'})
    assert r.status_code==401

@pytest.mark.parametrize('name,socket',[('Ryzen 5 5600','AM4'),('Ryzen 7 7700','AM5'),('Ryzen 9 9900X','AM5'),('i5-10400F','LGA1200'),('i5-12400F','LGA1700'),('Xeon E5-2666 v3','LGA2011-3')])
def test_cpu_sockets(name,socket): assert cpu_socket(name)==socket

def test_bundle_single_charge_and_slots():
    p=[{'slot':'Комплект','name':'bundle','price':3300,'bundle_items':['Ryzen 5 2600','B450M','16GB DDR4']}]
    f=flatten_parts(p);assert sum(x['price'] for x in f)==3300
    assert {x['slot'] for x in f}=={'CPU','Материнська плата','RAM'}
    assert not any(i['level']=='error' for i in check_compatibility(p))

def test_incompatible_and_unknown():
    p=[{'slot':'CPU','name':'Ryzen 5 2600','price':1},{'slot':'Материнська плата','name':'H510M','price':1},{'slot':'RAM','name':'16GB DDR3','price':1}]
    assert sum(i['level']=='error' for i in check_compatibility(p))>=2
    p=[{'slot':'CPU','name':'Ryzen 7 7700','price':1},{'slot':'Материнська плата','name':'B650M','price':1}]
    assert any(i['level']=='ok' for i in check_compatibility(p))

async def test_financials_and_auto_empty(client):
    p=[{'slot':'GPU','name':'RX 580 8GB','price':2000,'seller':'A'}, {'slot':'SSD','name':'SSD 512GB','price':1000,'seller':'shop','is_new':True}]
    f=await compute_financials(p)
    assert f['delivery']==110 and f['unique_sellers']==1
    assert f['net_profit']==f['sale_price_est']-f['commission']-f['total_cost']
    assert 'евристика' in f['sale_basis']
    assert (await auto_build(10000))['error']

async def test_demo_isolated_idempotent(client):
    from app.demo import Build
    from app.db import SessionLocal
    from sqlalchemy import delete
    async with SessionLocal() as s: await s.execute(delete(Build)); await s.commit()
    await seed_demo();await seed_demo(True)
    ls=(await client.get('/api/listings')).json();assert len(ls)==30
    market=(await client.get('/api/market/analytics')).json();assert market['total']==0
    demo=(await client.get('/api/market/analytics?include_demo=true')).json();assert demo['total']==24
    assert 'демо' in (await auto_build(10000))['error']


async def test_build_crud_sale_validation(client):
    p=[{'slot':'CPU','name':'Ryzen 5 2600','price':1500,'seller':'A'},{'slot':'Материнська плата','name':'B450M','price':1500,'seller':'A'},{'slot':'RAM','name':'16GB DDR4','price':900,'seller':'B'},{'slot':'GPU','name':'RX 580 8GB','price':2000,'seller':'C'},{'slot':'Блок живлення','name':'БЖ 600W','price':1600,'seller':'shop','is_new':True}]
    r=await client.post('/api/builds',json={'name':'test','status':'purchasing','parts':p});assert r.status_code==200,r.text
    b=r.json();bid=b['id'];assert b['net_profit']!=0
    b['status']='sold'
    assert (await client.put(f'/api/builds/{bid}',json=b)).status_code==422
    b['actual_sale']=11000;b['actual_costs']=[{'name':'all','amount':8000,'kind':'part'}]
    r=await client.put(f'/api/builds/{bid}',json=b);assert r.status_code==200,r.text
    assert r.json()['sold_at']
    assert any(b['id']==bid for b in (await client.get('/api/builds')).json())
    assert (await client.delete(f'/api/builds/{bid}')).json()['ok']

async def test_heuristics_risk_and_score():
    a=heuristic_analyze({'title':'RX 580 8GB','description':'під ремонт, не перевіряв','price':500,'photo':''},{'median':2500},['під ремонт','не перевіряв'])
    assert a['score']<5 and a['red_flags'] and a['analysis_mode']=='heuristic'
    assert sum(a['score_breakdown'].values())==pytest.approx(a['score'],abs=.1)
    b=heuristic_analyze({'title':'RX 580 8GB','description':'FurMark, домашнє використання','price':2000,'photo':'x','has_delivery':True},{'median':2600},[])
    assert b['score']>a['score']

async def test_ai_batch_fallback(monkeypatch):
    await set_setting('ai_api_key','fake')
    calls=[]
    async def fake(prompt,max_tokens=900): calls.append(prompt);return {'results':[{'invalid':True},{'invalid':True}]}
    monkeypatch.setattr(ai,'chat_json',fake)
    raws=[{'title':'RX 580 8GB','price':2000},{'title':'Ryzen 5 2600','price':1500}]
    a=await ai.analyze_batch(raws,[{},{}],[])
    assert len(a)==2 and len(calls)==1 and all(x['analysis_mode']=='heuristic' for x in a)
    await set_setting('ai_api_key','')

async def test_ai_valid_batch(monkeypatch):
    await set_setting('ai_api_key','fake')
    a=heuristic_analyze({'title':'RX 580','price':2000},{},[])
    a.pop('analysis_mode')
    async def fake(prompt,max_tokens=900):return {'results':[a]}
    monkeypatch.setattr(ai,'chat_json',fake)
    out=await ai.analyze_batch([{'title':'RX 580','price':2000}],[{}],[])
    assert out[0]['analysis_mode']=='ai'
    await set_setting('ai_api_key','')

async def test_scan_validation_and_stop(client):
    assert (await client.post('/api/scan/components',json={'min_listings':10})).status_code==422
    assert (await client.post('/api/scan/market',json={'price_min':20000,'price_max':10000})).status_code==422
    assert (await client.post('/api/scan/components/stop')).json()['ok']

async def test_blacklist_persists_and_store_price(client):
    await seed_demo(True)
    l=(await client.get('/api/listings')).json()[0]
    assert (await client.post(f'/api/listings/{l["id"]}/blacklist',json={'mode':'listing'})).json()['ok']
    assert all(x['id']!=l['id'] for x in (await client.get('/api/listings')).json())
    from app.db import SessionLocal
    from sqlalchemy import select
    async with SessionLocal() as s:
        row=(await s.execute(select(Listing).where(Listing.id==l['id']))).scalar_one()
        row.blacklisted=False;await s.commit()
    assert (await client.post('/api/store-prices',json={'model_key':'test','price':-1})).status_code==422
    assert (await client.post('/api/store-prices',json={'model_key':'test','price':123,'category':'SSD'})).json()['ok']
    rows=(await client.get('/api/store-prices')).json();assert any(x['model_key']=='test' for x in rows)
