import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "ecommerce.db"
SEED_PATH = BASE_DIR / "data" / "products.json"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL,
            description TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT,
            customer_email TEXT,
            total_amount REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()

    count = cur.execute("SELECT COUNT(*) AS count FROM products").fetchone()["count"]
    if count == 0 and SEED_PATH.exists():
        products = json.loads(SEED_PATH.read_text(encoding="utf-8"))
        for item in products:
            cur.execute("""
                INSERT INTO products (sku, name, category, price, stock, description)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                item["sku"],
                item["name"],
                item["category"],
                item["price"],
                item["stock"],
                item["description"]
            ))
        conn.commit()

    conn.close()
