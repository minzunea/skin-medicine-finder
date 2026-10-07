"""로컬 .env의 지정된 설정만 읽는다. 쉘 코드로 실행하지 않는다."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_local_settings():
    path = ROOT / '.env'
    if not path.exists():
        return
    allowed = {'MFDS_API_KEY', 'MFDS_INGREDIENT_ENDPOINT', 'INGREDIENT_DB_PATH'}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        name, value = line.split('=', 1)
        name, value = name.strip(), value.strip()
        if name not in allowed:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        os.environ.setdefault(name, value)
