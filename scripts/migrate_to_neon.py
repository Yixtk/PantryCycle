"""
Rebuild the PantryCycle database on a fresh Postgres (e.g. Neon).

Usage:
    export DATABASE_URL='postgresql://user:pass@host/db?sslmode=require'
    python scripts/migrate_to_neon.py /path/to/All_Recipes_Classified.xlsx

What it does:
    1. Creates recipes_classified from the Excel file.
    2. Re-runs the data-fix scripts in PantryCycle/database/ in the order
       they were first applied (cooking times, dinner tags, carbs,
       dietary tags, vegan tag).
    3. Creates an empty user_data table with every column the API uses.
Safe to re-run: it drops and recreates both tables.
"""
import os
import re
import sys
from pathlib import Path

import pandas as pd
import psycopg

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "PantryCycle" / "database"
SQL_ORDER = [
    "add_cooking_times.sql",
    "update_dinner_tags.sql",
    "add_carbohydrates.sql",
    "update_dietary_tags.sql",
    "update_vegan_tag.sql",
]

BOOL_COLS = [
    "breakfast", "lunch", "dinner",
    "is_vegetarian", "is_pescatarian", "is_gluten_free", "is_low_carb",
    "is_high_protein", "is_keto",
    "no_dairy", "no_eggs", "no_peanuts", "no_treenuts", "no_wheat",
    "no_soy", "no_shellfish",
]

RECIPES_DDL = """
CREATE TABLE recipes_classified (
    id INTEGER PRIMARY KEY,
    recipe_title TEXT,
    ingredients TEXT,
    cooking_instructions TEXT,
    category TEXT,
    nutrition_calories DOUBLE PRECISION,
    serving_size BIGINT,
    nutrition_per_serving TEXT,
    breakfast BOOLEAN, lunch BOOLEAN, dinner BOOLEAN,
    is_vegetarian BOOLEAN, is_pescatarian BOOLEAN, is_gluten_free BOOLEAN,
    is_low_carb BOOLEAN, is_high_protein BOOLEAN, is_keto BOOLEAN,
    no_dairy BOOLEAN, no_eggs BOOLEAN, no_peanuts BOOLEAN,
    no_treenuts BOOLEAN, no_wheat BOOLEAN, no_soy BOOLEAN,
    no_shellfish BOOLEAN,
    menstrual_phase_tag TEXT
);
"""

USERS_DDL = """
CREATE TABLE user_data (
    id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    first_name TEXT,
    last_name TEXT,
    password TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    birthday DATE,
    start_date DATE,
    end_date DATE,
    selected_meals JSONB,
    week_blocks JSONB,
    is_vegetarian BOOLEAN DEFAULT FALSE,
    is_vegan BOOLEAN DEFAULT FALSE,
    is_gluten_free BOOLEAN DEFAULT FALSE,
    is_dairy_free BOOLEAN DEFAULT FALSE,
    is_low_carb BOOLEAN DEFAULT FALSE,
    is_high_protein BOOLEAN DEFAULT FALSE,
    is_pescatarian BOOLEAN DEFAULT FALSE,
    is_keto BOOLEAN DEFAULT FALSE,
    no_dairy BOOLEAN DEFAULT FALSE,
    no_eggs BOOLEAN DEFAULT FALSE,
    no_peanuts BOOLEAN DEFAULT FALSE,
    no_treenuts BOOLEAN DEFAULT FALSE,
    no_wheat BOOLEAN DEFAULT FALSE,
    no_soy BOOLEAN DEFAULT FALSE,
    no_shellfish BOOLEAN DEFAULT FALSE,
    other JSONB DEFAULT '{}'::jsonb
);
"""


def load_recipes(xlsx):
    df = pd.read_excel(xlsx)
    df.columns = (df.columns.str.strip().str.lower().str.replace(" ", "_")
                  .str.replace("(", "", regex=False).str.replace(")", "", regex=False))
    df = df.drop_duplicates(subset="id", keep="first")
    for c in BOOL_COLS:
        df[c] = df[c].fillna(False).astype(bool)
    df = df.astype(object).where(pd.notna(df), None)
    return df


def split_sql(text):
    text = re.sub(r"--[^\n]*", "", text)
    return [s.strip() for s in text.split(";") if s.strip()]


def main():
    url = os.environ.get("DATABASE_URL")
    if not url or len(sys.argv) != 2:
        sys.exit("Set DATABASE_URL and pass the Excel path.")
    df = load_recipes(sys.argv[1])
    cols = list(df.columns)

    with psycopg.connect(url, autocommit=True) as conn:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS recipes_classified, user_data")
        cur.execute(RECIPES_DDL)
        cur.execute(USERS_DDL)

        with cur.copy(f"COPY recipes_classified ({', '.join(cols)}) FROM STDIN") as cp:
            for row in df.itertuples(index=False):
                cp.write_row(row)
        print(f"Loaded {len(df)} recipes")

        for name in SQL_ORDER:
            ok = bad = 0
            for stmt in split_sql((SQL_DIR / name).read_text()):
                if stmt.lstrip().upper().startswith("SELECT"):
                    continue  # report-only queries
                try:
                    cur.execute(stmt)
                    ok += 1
                except Exception as e:
                    bad += 1
                    print(f"  [{name}] skipped: {str(e).splitlines()[0]}")
            print(f"{name}: {ok} ran, {bad} skipped")

        cur.execute("SELECT count(*), count(*) FILTER (WHERE is_vegan),"
                    " count(prep_time), count(*) FILTER (WHERE dinner)"
                    " FROM recipes_classified")
        n, vegan, timed, dinner = cur.fetchone()
        print(f"Done: {n} recipes, {vegan} vegan, {timed} with times, {dinner} dinner")


if __name__ == "__main__":
    main()
