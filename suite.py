"""Frozen black-box acceptance suite for lookup_stock(rows, store, sku). Synthetic data only."""
FN = "lookup_stock"
R1 = {"store": "S1", "sku": "K1", "qty": 5}
CASES = [
    {"id": "match_both", "input": {"rows": [R1], "store": "S1", "sku": "K1"}, "expected": 5},
    {"id": "same_store_wrong_sku", "input": {"rows": [R1], "store": "S1", "sku": "K2"}, "expected": None},
    {"id": "same_sku_wrong_store", "input": {"rows": [R1], "store": "S2", "sku": "K1"}, "expected": None},
    {"id": "opposing_branches_second", "input": {"rows": [R1, {"store": "S2", "sku": "K1", "qty": 9}], "store": "S2", "sku": "K1"}, "expected": 9},
    {"id": "opposing_branches_first", "input": {"rows": [R1, {"store": "S2", "sku": "K1", "qty": 9}], "store": "S1", "sku": "K1"}, "expected": 5},
    {"id": "store_row_before_match", "input": {"rows": [{"store": "S1", "sku": "K2", "qty": 3}, R1], "store": "S1", "sku": "K1"}, "expected": 5},
    {"id": "zero_is_a_quantity", "input": {"rows": [{"store": "S1", "sku": "K1", "qty": 0}], "store": "S1", "sku": "K1"}, "expected": 0},
    {"id": "zero_beside_other_branch", "input": {"rows": [{"store": "S1", "sku": "K1", "qty": 0}, {"store": "S2", "sku": "K1", "qty": 4}], "store": "S1", "sku": "K1"}, "expected": 0},
    {"id": "missing_store", "input": {"rows": [R1], "store": "S3", "sku": "K1"}, "expected": None},
    {"id": "empty_rows", "input": {"rows": [], "store": "S1", "sku": "K1"}, "expected": None},
]
