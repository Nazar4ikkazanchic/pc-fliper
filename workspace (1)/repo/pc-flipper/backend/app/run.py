"""Single-server production entry point."""
import os
from pathlib import Path
import uvicorn

if __name__ == '__main__':
    root=Path(__file__).resolve().parents[2]
    if not (root/'frontend'/'dist'/'index.html').exists():
        raise SystemExit('Frontend не зібрано. Виконайте start.sh / start.bat або npm run build.')
    uvicorn.run('app.main:app',host='0.0.0.0',port=int(os.environ.get('PORT','8000')),workers=1,ws_ping_interval=20,ws_ping_timeout=20)
