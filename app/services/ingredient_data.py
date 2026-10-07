"""검증용 가상 데이터 또는 담당 기능 전용 SQLite 자료를 읽는다."""
import os
import sqlite3
from pathlib import Path
from app.services.duplicates import Drug, Ingredient
from app.config import load_local_settings

SAMPLE_DRUGS = {
    "SAMPLE-A": Drug("SAMPLE-A", "샘플 단일제 A", (Ingredient("SAMPLE-001", "가상 유효성분 가"),)),
    "SAMPLE-B": Drug("SAMPLE-B", "샘플 복합제 B", (Ingredient("SAMPLE-001", "가상 유효성분 가"), Ingredient("SAMPLE-002", "가상 유효성분 나"))),
    "SAMPLE-C": Drug("SAMPLE-C", "샘플 단일제 C", (Ingredient("SAMPLE-003", "가상 유효성분 다"),)),
    "SAMPLE-D": Drug("SAMPLE-D", "샘플 성분 미확인 D", (), False),
}


def load_drugs():
    load_local_settings()
    db_path = os.environ.get("INGREDIENT_DB_PATH")
    if not db_path:
        return SAMPLE_DRUGS, {"sample": True, "source": "로직 검증용 가상 데이터", "as_of": "실제 의약품 자료 아님"}
    # 지정한 DB가 없거나 읽기에 실패해도 샘플로 대신하지 않는다.
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as conn:
        records = conn.execute("SELECT item_seq, name, ingredients_complete FROM ingredient_drugs ORDER BY item_seq").fetchall()
        ingredients = {}
        for item_seq, code, name in conn.execute("SELECT item_seq, ingredient_code, ingredient_name FROM active_ingredients ORDER BY ingredient_code"):
            ingredients.setdefault(item_seq, []).append(Ingredient(code or "", name or ""))
        metadata = conn.execute("SELECT source, as_of FROM ingredient_metadata WHERE id = 1").fetchone()
        if not metadata or not all(metadata):
            raise sqlite3.DatabaseError("성분 자료의 출처·기준일이 없습니다.")
        drugs = {seq: Drug(seq, name, tuple(ingredients.get(seq, [])), complete == 1) for seq, name, complete in records}
    return drugs, {"sample": False, "source": metadata[0], "as_of": metadata[1]}
