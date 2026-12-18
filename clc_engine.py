"""clc_engine: reusable correction-loop engine (stdlib only, no network, no model calls).

A separate builder and a separate examiner are supplied through an *adapter*; this module only decides.
  adapter.build(attempt, previous_bytes_or_None, packet_or_None) -> {"candidate": bytes, "certain": bool, "problems": [str]}
  adapter.examine(attempt, candidate_bytes) -> {"report": obj_or_None, "certain": bool, "problems": [str],
                                                "candidate_sha256_seen": str}
Decisions are made by this controller from measured data: pass | fail (verified semantic failure) | hold (anything uncertain).
"""
import ast, hashlib, json, os

SCHEMA = "clc-report/1"
BANNED_NAMES = {"eval", "exec", "open", "compile", "__import__", "getattr", "setattr", "delattr", "globals", "locals",
                "vars", "input", "print", "breakpoint", "exit", "quit", "help", "memoryview"}
SAFE_BUILTINS = {n: __builtins__[n] if isinstance(__builtins__, dict) else getattr(__builtins__, n)
                 for n in ("len", "range", "enumerate", "zip", "any", "all", "min", "max", "sorted", "isinstance",
                           "str", "int", "bool", "list", "dict", "tuple", "set", "abs", "sum")}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def strict_eq(a, b):
    """Equality that distinguishes 0 / False / None / 0.0 (compares canonical JSON)."""
    try:
        return canon(a) == canon(b)
    except (TypeError, ValueError):
        return False


def static_check(src, fn, max_bytes=4000):
    """Candidate must be one small pure function: no imports, no banned names, no dunder attributes, no other statements."""
    if not isinstance(src, (bytes, bytearray)) or len(src) > max_bytes:
        return ["candidate_size_or_type"]
    try:
        tree = ast.parse(bytes(src).decode("utf-8"))
    except Exception:
        return ["candidate_unparseable"]
    bad = []
    body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(getattr(n, "value", None), ast.Constant)
                                         and isinstance(n.value.value, str))]
    if len(body) != 1 or not isinstance(body[0], ast.FunctionDef) or body[0].name != fn:
        bad.append("candidate_shape_not_single_function:" + fn)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Lambda, ast.Await, ast.Yield)):
            bad.append("forbidden_node:" + type(n).__name__)
        if isinstance(n, ast.Name) and n.id in BANNED_NAMES:
            bad.append("banned_name:" + n.id)
        if isinstance(n, ast.Attribute) and n.attr.startswith("_"):
            bad.append("private_attribute:" + n.attr)
    return sorted(set(bad))


def run_candidate(src, spec):
    """Controller-side independent recomputation of every case (candidate already static-checked)."""
    ns = {"__builtins__": dict(SAFE_BUILTINS)}
    exec(compile(bytes(src).decode("utf-8"), "<candidate>", "exec"), ns)
    f, out = ns[spec["fn"]], {}
    for c in spec["cases"]:
        try:
            out[c["id"]] = f(**json.loads(canon(c["input"])))
        except Exception as e:
            out[c["id"]] = {"__raised__": type(e).__name__}
    return out


def judge(report, spec, candidate_sha, candidate_src=None):
    """-> {"decision": pass|fail|hold, "reasons": [...], "failed_ids": [...], "cases": [...], "packet": dict|None}"""
    def hold(*why):
        return {"decision": "hold", "reasons": list(why), "failed_ids": [], "cases": [], "packet": None}
    if not isinstance(report, dict):
        return hold("report_missing_or_not_object")
    if set(report) != {"schema", "script_sha256", "suite_sha256", "candidate_sha256", "cases"} or report.get("schema") != SCHEMA:
        return hold("report_schema")
    for k, want in (("script_sha256", spec["script_sha256"]), ("suite_sha256", spec["suite_sha256"]), ("candidate_sha256", candidate_sha)):
        if report.get(k) != want:
            return hold("hash_mismatch:" + k)
    rc = report["cases"]
    if not isinstance(rc, list) or not all(isinstance(c, dict) and set(c) == {"id", "expected", "actual"} for c in rc):
        return hold("cases_shape")
    ids = [c["id"] for c in rc]
    if not all(isinstance(i, str) for i in ids) or sorted(ids) != sorted(c["id"] for c in spec["cases"]) or len(set(ids)) != len(ids):
        return hold("case_ids_incomplete_or_extra")
    frozen = {c["id"]: c for c in spec["cases"]}
    for c in rc:
        if not strict_eq(c["expected"], frozen[c["id"]]["expected"]):
            return hold("expected_differs_from_frozen:" + c["id"])
    if candidate_src is not None:
        again = run_candidate(candidate_src, spec)
        for c in rc:
            if not strict_eq(c["actual"], again[c["id"]]):
                return hold("report_not_reproducible:" + c["id"])
    cases = [{"id": c["id"], "expected": c["expected"], "actual": c["actual"], "ok": strict_eq(c["expected"], c["actual"])}
             for c in sorted(rc, key=lambda c: c["id"])]
    failed = [c for c in cases if not c["ok"]]
    if not failed:
        return {"decision": "pass", "reasons": [], "failed_ids": [], "cases": cases, "packet": None}
    packet = {"schema": "clc-failure/1", "failed": [{"id": c["id"], "input": frozen[c["id"]]["input"], "expected": c["expected"],
                                                      "actual": c["actual"]} for c in failed]}
    return {"decision": "fail", "reasons": ["semantic_failure"], "failed_ids": [c["id"] for c in failed], "cases": cases, "packet": packet}


class AcceptanceStore:
    """Persist acceptance at most once per stable job id (O_EXCL file). Returns False on duplicate."""
    def __init__(self, directory):
        self.dir = directory

    def persist(self, job_id, record):
        os.makedirs(self.dir, exist_ok=True)
        try:
            fd = os.open(os.path.join(self.dir, job_id + ".accepted.json"), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "wb") as f:
            f.write(canon(record))
        return True


def job_id(spec):
    return sha(canon({k: spec[k] for k in ("job", "fn", "cases", "script_sha256", "suite_sha256")}))[:16]


def run_loop(adapter, spec, store, max_corrections=2, on_event=None):
    """Drive build -> examine -> (fail -> corrected build -> fresh examine) with hard caps. Never raises for adapter faults."""
    ev = (lambda *a, **k: on_event(*a, **k)) if on_event else (lambda *a, **k: None)
    jid, attempts, seen, prev, packet = job_id(spec), [], set(), None, None
    res = {"job_id": jid, "status": None, "reason": None, "attempts": attempts, "final_candidate_sha256": None}

    def end(status, reason):
        res["status"], res["reason"] = status, reason
        ev("end", status=status, reason=reason)
        return res
    for n in range(1, max_corrections + 2):
        in_digest = sha(canon({"previous": sha(prev) if prev else None, "packet": packet}))
        ev("build_start", attempt=n, input_digest=in_digest)
        try:
            b = adapter.build(n, prev, packet)
        except BaseException as exc:
            return end("hold", "build_error:" + type(exc).__name__)
        if not isinstance(b, dict) or not b.get("certain") or b.get("problems") or not isinstance(b.get("candidate"), (bytes, bytearray)):
            return end("hold", "build_uncertain:" + ",".join(map(str, (b or {}).get("problems") or ["?"]))[:200])
        cand = bytes(b["candidate"])
        cs = sha(cand)
        bad = static_check(cand, spec["fn"])
        if bad:
            return end("hold", "candidate_unsafe:" + ",".join(bad)[:200])
        if n == 1 and spec.get("baseline_sha256") and cs != spec["baseline_sha256"]:
            return end("hold", "baseline_not_byte_identical")
        if prev is not None and cs == sha(prev):
            return end("stopped", "unchanged_candidate")
        if cs in seen:
            return end("stopped", "repeated_candidate")
        seen.add(cs)
        ev("examine_start", attempt=n, candidate_sha256=cs)
        try:
            e = adapter.examine(n, cand)
        except BaseException as exc:
            return end("hold", "examine_error:" + type(exc).__name__)
        if not isinstance(e, dict) or not e.get("certain") or e.get("problems"):
            return end("hold", "examine_uncertain:" + ",".join(map(str, (e or {}).get("problems") or ["?"]))[:200])
        if e.get("candidate_sha256_seen") != cs:
            return end("hold", "candidate_changed_on_examiner_side")
        j = judge(e.get("report"), spec, cs, cand)
        out_digest = sha(canon({"report": e.get("report")})) if isinstance(e.get("report"), dict) else None
        attempts.append({"attempt": n, "candidate_sha256": cs, "decision": j["decision"], "reasons": j["reasons"],
                         "failed_ids": j["failed_ids"], "cases": j["cases"], "input_digest": in_digest, "output_digest": out_digest})
        ev("judged", attempt=n, decision=j["decision"], failed_ids=j["failed_ids"])
        if j["decision"] == "hold":
            return end("hold", "judge_hold:" + ",".join(j["reasons"]))
        if j["decision"] == "pass":
            if not store.persist(jid, {"job_id": jid, "candidate_sha256": cs, "input_digest": in_digest, "output_digest": out_digest, "attempt": n}):
                return end("hold", "duplicate_acceptance")
            res["final_candidate_sha256"] = cs
            return end("accepted", "pass_after_%d_correction(s)" % (n - 1))
        if n == max_corrections + 1:
            return end("stopped", "budget_exhausted")
        prev, packet = cand, j["packet"]
    return end("hold", "unreachable")
