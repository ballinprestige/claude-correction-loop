def lookup_stock(rows, store, sku):
    """Return the quantity (0 is meaningful) for the row matching BOTH store and sku, else None."""
    for row in rows:
        if row["store"] == store and row["sku"] == sku:
            return row["qty"]
    return None
