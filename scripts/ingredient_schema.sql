-- 담당 기능 전용 DB 스키마. 유효성분만 적재하고 첨가제는 제외한다.
CREATE TABLE ingredient_drugs (
  item_seq TEXT PRIMARY KEY, name TEXT NOT NULL,
  ingredients_complete INTEGER NOT NULL DEFAULT 0 CHECK (ingredients_complete IN (0, 1))
);
CREATE TABLE active_ingredients (
  item_seq TEXT NOT NULL REFERENCES ingredient_drugs(item_seq),
  ingredient_code TEXT NOT NULL, ingredient_name TEXT NOT NULL,
  PRIMARY KEY (item_seq, ingredient_code)
);
CREATE TABLE ingredient_metadata (
  id INTEGER PRIMARY KEY CHECK (id = 1), source TEXT NOT NULL, as_of TEXT NOT NULL
);
