"""원료코드 기준 비교. 데이터 미확인 상태는 중복 결과와 독립적이다."""
from collections import defaultdict
from dataclasses import dataclass
from app.schemas import MIN_COMPARE_ITEMS, MAX_SELECTED_ITEMS, DuplicateResult


@dataclass(frozen=True)
class Ingredient:
    code: str
    name: str


@dataclass(frozen=True)
class Drug:
    item_seq: str
    name: str
    ingredients: tuple[Ingredient, ...]
    complete: bool = True


def compare_ingredients(item_seqs: list[str], drugs: dict[str, Drug]) -> DuplicateResult:
    selected = sorted(set(item_seqs))
    if not MIN_COMPARE_ITEMS <= len(selected) <= MAX_SELECTED_ITEMS:
        raise ValueError(f"서로 다른 약을 {MIN_COMPARE_ITEMS}~{MAX_SELECTED_ITEMS}개 선택해 주세요.")
    groups = defaultdict(dict)
    names = {}
    unverified = []
    for item_seq in selected:
        drug = drugs.get(item_seq)
        if drug is None:
            unverified.append({"item_seq": item_seq, "name": item_seq})
            continue
        if not drug.complete or not drug.ingredients or any(not i.code or not i.name for i in drug.ingredients):
            unverified.append({"item_seq": item_seq, "name": drug.name})
        for ingredient in drug.ingredients:
            if ingredient.code and ingredient.name:
                groups[ingredient.code][item_seq] = {"item_seq": item_seq, "name": drug.name}
                names.setdefault(ingredient.code, ingredient.name)
    duplicates = [
        {"code": code, "name": names[code], "drugs": list(group.values())}
        for code, group in sorted(groups.items()) if len(group) >= 2
    ]
    return {"duplicates": duplicates, "unverified_items": unverified,
            "duplicates_complete": not unverified}
