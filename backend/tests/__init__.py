"""백엔드 테스트 (backend/app 외부에 위치).

실행: backend/.venv/Scripts/python.exe -m pytest tests/ -v  (backend/ 디렉터리에서)
"""
import sys
from pathlib import Path

# backend/ 루트를 sys.path에 추가해 app 패키지를 임포트 가능하게 한다.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
