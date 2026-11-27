import os, tempfile
from pathlib import Path
os.environ['FLIPPER_DB']=str(Path(tempfile.mkdtemp(prefix='flipper-test-'))/'test.db')
os.environ['FLIPPER_ACCESS_TOKEN']='test-access-token-123456'
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.db import init_db, engine

@pytest.fixture
async def client():
    await init_db()
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://testserver',headers={'x-access-token':os.environ['FLIPPER_ACCESS_TOKEN']}) as c:
        yield c
    await engine.dispose()
