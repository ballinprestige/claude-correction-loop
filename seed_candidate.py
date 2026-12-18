def lookup_stock(rows, store, sku):
    """SEEDED REGRESSION (deliberate, not a spontaneous discovery): matches the store only and ignores the SKU."""
    for row in rows:
        if row["store"] == store:
            return row["qty"]
    return None
