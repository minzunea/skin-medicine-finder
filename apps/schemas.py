"""기능 연결의 공통 자료형. 현재 서버 렌더링 방식의 Python 결과 계약이다."""
from typing import TypedDict

MIN_COMPARE_ITEMS = 2
MAX_SELECTED_ITEMS = 5


class ItemReference(TypedDict):
    item_seq: str
    name: str


class DuplicateGroup(TypedDict):
    code: str
    name: str
    drugs: list[ItemReference]


class DuplicateResult(TypedDict):
    duplicates: list[DuplicateGroup]
    unverified_items: list[ItemReference]
    duplicates_complete: bool
