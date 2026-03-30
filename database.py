import sqlite3
import os
from datetime import datetime

DB_PATH = os.getenv("DB_PATH", "liveleads.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS brands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT,
            bio TEXT,
            followers INTEGER DEFAULT 0,
            following INTEGER DEFAULT 0,
            posts INTEGER DEFAULT 0,
            profile_url TEXT,
            website TEXT,
            email TEXT,
            niche TEXT,
            language TEXT DEFAULT 'FR',
            status TEXT DEFAULT 'new',
            notes TEXT,
            found_via TEXT DEFAULT 'scrape',
            created_at TEXT DEFAULT (datetime('now')),
            contacted_at TEXT,
            replied_at TEXT,
            signed_at TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            language TEXT DEFAULT 'FR',
            generated_at TEXT DEFAULT (datetime('now')),
            sent_at TEXT,
            FOREIGN KEY (brand_id) REFERENCES brands(id)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            niche TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            total_scraped INTEGER DEFAULT 0,
            total_contacted INTEGER DEFAULT 0
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            brand_id INTEGER,
            brand_username TEXT,
            details TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    conn.commit()
    conn.close()


def add_log(action, brand_id=None, brand_username=None, details=None):
    conn = get_db()
    conn.execute(
        "INSERT INTO logs (action, brand_id, brand_username, details) VALUES (?, ?, ?, ?)",
        (action, brand_id, brand_username, details)
    )
    conn.commit()
    conn.close()
