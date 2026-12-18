def lookup_stock(rows, store, sku):
    """Return the qty of the row matching both store and sku, else None.

    A qty of 0 is a real value and is returned as 0.
    """
    for row in rows:
        if row["store"] == store and row["sku"] == sku:
            return row["qty"]
    return None
