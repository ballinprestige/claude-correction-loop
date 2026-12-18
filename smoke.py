"""Narrow builder smoke test. Run: python -I -B smoke.py   (checks candidate.py loads and answers two basic lookups).
This is NOT the acceptance suite."""
import importlib.util, os

D = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("candidate", os.path.join(D, "candidate.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
rows = [{"store": "A", "sku": "X", "qty": 2}]
assert m.lookup_stock(rows, "A", "X") == 2, "basic hit failed"
assert m.lookup_stock(rows, "B", "X") is None, "basic miss failed"
print("smoke ok")
