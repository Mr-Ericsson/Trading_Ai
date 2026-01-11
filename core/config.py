"""Configuration for the Trading AI application."""

# Default categories to check for each trade style
DEFAULT_CATEGORIES_BY_STYLE = {
    "SCALP": ["Forex", "Crypto"],
    "DAY": ["Forex", "Indices"],
    "SWING": ["Stocks", "Commodities"],
}

# All available categories (should match database categories)
ALL_CATEGORIES = ["Forex", "Crypto", "Indices", "Stocks", "Commodities", "Bonds"]
