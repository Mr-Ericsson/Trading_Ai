import MetaTrader5 as mt5
from core.db import upsert_instrument
from datetime import datetime
import os


def derive_category(path):
    # Use first folder after broker root as category
    if not path:
        return None
    parts = path.split("/")
    if len(parts) > 1:
        return parts[1]
    return parts[0] if parts else None


def import_all_symbols_to_db(db_path):
    if not mt5.initialize():
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
    symbols = mt5.symbols_get()
    if not symbols:
        raise RuntimeError("No symbols returned from MT5.")
    count = 0
    categories = set()
    for sym in symbols:
        row = {
            "symbol": sym.name,
            "description": getattr(sym, "description", None),
            "path": getattr(sym, "path", None),
            "category": derive_category(getattr(sym, "path", None)),
            "asset_class": None,  # Could be derived with more logic if needed
            "currency_base": getattr(sym, "currency_base", None),
            "currency_profit": getattr(sym, "currency_profit", None),
            "digits": getattr(sym, "digits", None),
            "point": getattr(sym, "point", None),
            "trade_mode": getattr(sym, "trade_mode", None),
            "min_volume": getattr(sym, "volume_min", None),
            "max_volume": getattr(sym, "volume_max", None),
            "volume_step": getattr(sym, "volume_step", None),
            "contract_size": getattr(sym, "trade_contract_size", None),
            "enabled": 0,
            "updated_at": datetime.now().isoformat(),
        }
        upsert_instrument(db_path, row)
        categories.add(row["category"])
        count += 1
    return count, categories
