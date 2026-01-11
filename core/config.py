"""Configuration for the Trading AI application."""

# Default categories to check for each trade style
DEFAULT_CATEGORIES_BY_STYLE = {
    "SCALP": ["Forex", "Forex Exotics", "Commodities", "Indices", "Energy", "Crypto"],
    "DAY": [
        "Forex",
        "Forex Exotics",
        "Commodities",
        "Indices",
        "Energy",
        "Soft Commodity",
        "Crypto",
    ],
    "SWING": ["Commodities", "Equities", "Energy"],
}

# All available categories (should match database categories)
ALL_CATEGORIES = ["Forex", "Crypto", "Indices", "Stocks", "Commodities", "Bonds"]
