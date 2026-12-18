"""Frozen examiner script. Run: python -I -B examine.py   (reads candidate.py + suite.py beside it, writes examine_report.json).
Exits normally (0) when it measured a semantic red; a crash means no report, which the controller treats as a hold."""
import hashlib, importlib.util, json, os

D = os.path.dirname(os.path.abspath(__file__))


def _sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(D, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


suite, cand = _load("suite"), _load("candidate")
fn, cases = getattr(cand, suite.FN), []
for c in suite.CASES:
    try:
        actual = fn(**json.loads(json.dumps(c["input"])))
        json.dumps(actual)
    except Exception as e:
        actual = {"__raised__": type(e).__name__}
    cases.append({"id": c["id"], "expected": c["expected"], "actual": actual})
rep = {"schema": "clc-report/1", "script_sha256": _sha(os.path.join(D, "examine.py")), "suite_sha256": _sha(os.path.join(D, "suite.py")),
       "candidate_sha256": _sha(os.path.join(D, "candidate.py")), "cases": cases}
with open(os.path.join(D, "examine_report.json"), "w", encoding="utf-8") as f:
    json.dump(rep, f, sort_keys=True)
bad = [c["id"] for c in cases if json.dumps(c["expected"]) != json.dumps(c["actual"])]
print("examined %d cases, %d red" % (len(cases), len(bad)))
