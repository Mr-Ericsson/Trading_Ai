import os
import sqlite3


def init_db(db_path: str):
    import os
    import sqlite3

    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        """
CREATE TABLE IF NOT EXISTS instruments (
symbol TEXT PRIMARY KEY,
description TEXT,
path TEXT,
category TEXT,
asset_class TEXT,
currency_base TEXT,
currency_profit TEXT,
digits INTEGER,
point REAL,
trade_mode INTEGER,
min_volume REAL,
max_volume REAL,
volume_step REAL,
contract_size REAL,
enabled INTEGER DEFAULT 0,
updated_at TEXT
)
"""
    )
    c.execute(
        """
CREATE TABLE IF NOT EXISTS instrument_trade_types (
symbol TEXT,
trade_type TEXT,
enabled INTEGER DEFAULT 0,
PRIMARY KEY(symbol, trade_type)
)
"""
    )
    c.execute(
        """
CREATE TABLE IF NOT EXISTS settings (
key TEXT PRIMARY KEY,
value TEXT
)
"""
    )
    c.execute(
        """
CREATE TABLE IF NOT EXISTS trade_log (
id INTEGER PRIMARY KEY AUTOINCREMENT,
created_at TEXT,
symbol TEXT,
timeframe TEXT,
trade_type TEXT,
strategy TEXT,
bias TEXT,
entry_price REAL,
sl REAL,
tp REAL,
risk_usd REAL,
rr REAL,
confidence INTEGER,
result TEXT NULL,
pnl_usd REAL NULL,
notes TEXT NULL
)
"""
    )
    # Seed settings
    c.execute("SELECT COUNT(*) FROM settings")
    if c.fetchone()[0] == 0:
        c.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            ("risk_usd", "100"),
        )
        c.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("rr", "1.0")
        )
    conn.commit()
    conn.close()


def derive_category(path: str) -> str:
    """Derive category from path."""
    if not path:
        return ""
    p = str(path).strip()
    if "\\" in p:
        return p.split("\\", 1)[0].strip()
    return p


# Upsert instrument row
def upsert_instrument(db_path: str, row: dict):
    import datetime

    row = row.copy()
    row["updated_at"] = datetime.datetime.now().isoformat()
    keys = [
        "symbol",
        "description",
        "path",
        "category",
        "asset_class",
        "currency_base",
        "currency_profit",
        "digits",
        "point",
        "trade_mode",
        "min_volume",
        "max_volume",
        "volume_step",
        "contract_size",
        "enabled",
        "updated_at",
    ]
    # Derive category from path
    row['category'] = derive_category(row.get('path', ''))
    values = [row.get(k) for k in keys]
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    # Fetch current enabled value if symbol exists
    c.execute("SELECT enabled FROM instruments WHERE symbol=?", (row["symbol"],))
    res = c.fetchone()
    was_existing = res is not None
    if was_existing:
        # Preserve enabled value for existing symbols
        row["enabled"] = res[0]
        values = [row.get(k) for k in keys]
        c.execute(
            f"""
            INSERT INTO instruments ({','.join(keys)})
            VALUES ({','.join(['?']*len(keys))})
            ON CONFLICT(symbol) DO UPDATE SET
            {', '.join([f'{k}=excluded.{k}' for k in keys if k not in ['symbol','enabled']])}
            """,
            values,
        )
    else:
        # Set enabled=0 for new symbols
        row["enabled"] = 0
        values = [row.get(k) for k in keys]
        c.execute(
            f"""
            INSERT INTO instruments ({','.join(keys)})
            VALUES ({','.join(['?']*len(keys))})
            ON CONFLICT(symbol) DO UPDATE SET
            {', '.join([f'{k}=excluded.{k}' for k in keys if k != 'symbol'])}
            """,
            values,
        )
    conn.commit()
    conn.close()
    return "updated" if was_existing else "inserted"


# Enable/disable instrument
def set_instrument_enabled(db_path: str, symbol: str, enabled: int):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("UPDATE instruments SET enabled=? WHERE symbol=?", (enabled, symbol))
    conn.commit()
    conn.close()


# List instruments (optionally filter by category and/or enabled)
def list_instruments(db_path: str, category=None, enabled=None):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    q = "SELECT * FROM instruments WHERE 1=1"
    params = []
    if category:
        q += " AND category=?"
        params.append(category)
    if enabled is not None:
        q += " AND enabled=?"
        params.append(enabled)
    q += " ORDER BY symbol"
    c.execute(q, params)
    rows = c.fetchall()
    conn.close()
    return rows


# Enable/disable trade type for symbol
def set_trade_type_enabled(db_path: str, symbol: str, trade_type: str, enabled: int):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        """INSERT OR IGNORE INTO instrument_trade_types (symbol, trade_type, enabled) VALUES (?, ?, 0)""",
        (symbol, trade_type),
    )
    c.execute(
        "UPDATE instrument_trade_types SET enabled=? WHERE symbol=? AND trade_type=?",
        (enabled, symbol, trade_type),
    )
    conn.commit()
    conn.close()


# List symbols for trade_type (enabled only)
def list_symbols_for_trade_type(db_path: str, trade_type: str):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        """
        SELECT i.symbol FROM instruments i
        JOIN instrument_trade_types t ON i.symbol = t.symbol
        WHERE t.trade_type=? AND t.enabled=1 AND i.enabled=1
        ORDER BY i.symbol
        """,
        (trade_type,),
    )
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]


def get_setting(db_path: str, key: str, default=None):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else default


# Get all enabled symbols for a trade_type
def get_symbols_for_trade_type(db_path: str, trade_type: str):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        """
        SELECT s.symbol FROM symbols s
        JOIN symbol_trade_types stt ON s.symbol = stt.symbol
        WHERE stt.trade_type = ? AND s.enabled = 1
        ORDER BY s.symbol
    """,
        (trade_type,),
    )
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]


def normalize_categories(db_path: str):
    import sqlite3

    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT symbol, category FROM instruments WHERE category IS NOT NULL")
    rows = c.fetchall()
    updated = 0
    for symbol, category in rows:
        if category and "\\" in category:
            base_cat = category.split("\\")[0]
            c.execute(
                "UPDATE instruments SET category=? WHERE symbol=?", (base_cat, symbol)
            )
            updated += 1
    conn.commit()
    # Get unique categories after fix
    c.execute("SELECT DISTINCT category FROM instruments WHERE category IS NOT NULL")
    cats = sorted([r[0] for r in c.fetchall()])
    conn.close()
    return updated, cats


def list_distinct_categories(db_path: str) -> list[str]:
    """Fetch distinct, non-empty categories from the instruments table."""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT DISTINCT category FROM instruments
            WHERE category IS NOT NULL AND TRIM(category) <> ''
            ORDER BY category;
            """
        )
        return [row[0] for row in cursor.fetchall()]
    finally:
        conn.close()


def backfill_categories(db_path: str):
    """Backfill categories for existing rows based on path."""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE instruments
            SET category =
              CASE
                WHEN path IS NULL OR TRIM(path) = '' THEN category
                WHEN instr(path, '\\') > 0 THEN TRIM(substr(path, 1, instr(path, '\\') - 1))
                ELSE TRIM(path)
              END
            WHERE category IS NULL OR TRIM(category) = '';
            """
        )
        conn.commit()
    finally:
        conn.close()
