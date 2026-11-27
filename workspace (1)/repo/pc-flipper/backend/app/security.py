"""Local access token: protects API keys and financial data on the LAN."""
import hmac, os, secrets
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from .db import DB_PATH

TOKEN_FILE = DB_PATH.with_name('.access-token')
def access_token():
    token = os.environ.get('FLIPPER_ACCESS_TOKEN', '').strip()
    if not token:
        if not TOKEN_FILE.exists():
            TOKEN_FILE.write_text(secrets.token_urlsafe(24), encoding='utf-8')
            try: TOKEN_FILE.chmod(0o600)
            except OSError: pass
        token = TOKEN_FILE.read_text(encoding='utf-8').strip()
    if len(token) < 8:
        raise RuntimeError('FLIPPER_ACCESS_TOKEN має містити щонайменше 8 символів')
    return token

def authorized(request: Request):
    supplied = request.headers.get('x-access-token', '') or request.cookies.get('flipper_access', '')
    return hmac.compare_digest(supplied, access_token())

async def security_middleware(request: Request, call_next):
    path = request.url.path
    protected = path.startswith('/api/') or path == '/ws'
    if protected and not authorized(request):
        return JSONResponse({'detail': 'Потрібен локальний код доступу'}, status_code=401)
    if protected and request.method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin')
        if origin:
            parsed = urlsplit(origin)
            if parsed.netloc != request.headers.get('host') or parsed.scheme not in ('http', 'https'):
                return JSONResponse({'detail': 'Запит із стороннього сайта заблоковано'}, status_code=403)
    if path == '/api/health':
        return await call_next(request)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    if path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    return response
