"""Offline audit: python -I -B audit.py [trace.json]
No model, no network, no spend. Runs the real frozen suite (examine.py in a temp copy) and the real engine on
example candidates, asserts the controller decisions, and optionally replays the included measured trace. Only
public/trace.json (byte-pinned) and its two byte-pinned candidates are accepted; anything else is rejected before
any execution. This is an integrity allowlist, not a sandbox."""
import hashlib, importlib.util, json, os, re, shutil, stat, subprocess, sys, tempfile

D = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    s = importlib.util.spec_from_file_location(name, os.path.join(D, name + ".py"))
    m = importlib.util.module_from_spec(s)
    sys.modules[name] = m
    s.loader.exec_module(m)
    return m


E, SUITE = _load("clc_engine"), _load("suite")


def _rd(n):
    with open(os.path.join(D, n), "rb") as f:
        return f.read()


def make_spec(baseline=None):
    sp = {"job": "stock-lookup", "fn": SUITE.FN, "cases": SUITE.CASES, "script_sha256": E.sha(_rd("examine.py")),
          "suite_sha256": E.sha(_rd("suite.py"))}
    if baseline:
        sp["baseline_sha256"] = E.sha(baseline)
    return sp


def measure(cand):
    """Really execute the frozen examiner on a candidate in a scratch copy. -> (report, candidate_sha_seen, rc)"""
    t = tempfile.mkdtemp(prefix="clc_")
    try:
        for n in ("examine.py", "suite.py"):
            shutil.copy(os.path.join(D, n), t)
        with open(os.path.join(t, "candidate.py"), "wb") as f:
            f.write(cand)
        p = subprocess.run([sys.executable, "-I", "-B", "examine.py"], cwd=t, capture_output=True, timeout=60)
        rp = os.path.join(t, "examine_report.json")
        rep = None
        if p.returncode == 0 and os.path.isfile(rp):
            with open(rp, encoding="utf-8") as f:
                rep = json.load(f)
        with open(os.path.join(t, "candidate.py"), "rb") as f:
            seen = E.sha(f.read())
        return rep, seen, p.returncode
    finally:
        shutil.rmtree(t, ignore_errors=True)


SEED, FIXED = _rd("seed_candidate.py"), _rd("fixed_example.py")


class Fake:
    """Adapter stand-in: scripted builder outputs, real examiner execution, optional report tampering."""
    def __init__(self, cands, tamper=None, certain=True, seen=None):
        self.cands, self.tamper, self.certain, self.seen, self.builds = list(cands), tamper, certain, seen, []

    def build(self, n, prev, packet):
        self.builds.append((n, prev, packet))
        return {"candidate": self.cands[min(n - 1, len(self.cands) - 1)], "certain": True, "problems": []}

    def examine(self, n, cand):
        rep, seen, rc = measure(cand)
        if self.tamper and rep:
            rep = self.tamper(rep)
        return {"report": rep, "certain": self.certain, "problems": [] if self.certain else ["scripted_uncertain"],
                "candidate_sha256_seen": self.seen or seen}


def loop(adapter, store_dir, **kw):
    return E.run_loop(adapter, make_spec(SEED), E.AcceptanceStore(store_dir), **kw)


def forge_all_pass(rep):
    for c in rep["cases"]:
        c["actual"] = c["expected"]
    return rep


def _mut(f):
    def g(rep):
        f(rep)
        return rep
    return g


def scenarios():
    """-> list of (name, ok, detail). Each scenario asserts a controller decision."""
    out, tmp = [], tempfile.mkdtemp(prefix="clcstore_")

    def check(name, cond, detail=""):
        out.append((name, bool(cond), str(detail)[:200]))
    try:
        sd = lambda n: os.path.join(tmp, n)
        # 1 failing then repaired
        a = Fake([SEED, FIXED])
        r = loop(a, sd("s1"))
        check("seed_fails_semantically", r["attempts"][0]["decision"] == "fail" and "same_store_wrong_sku" in r["attempts"][0]["failed_ids"], r["attempts"][0]["failed_ids"])
        check("failure_packet_routed_to_new_builder", a.builds[1][1] == SEED and a.builds[1][2]["failed"], a.builds[1][2] and a.builds[1][2]["schema"])
        check("repaired_candidate_accepted", r["status"] == "accepted" and len(r["attempts"]) == 2 and r["attempts"][1]["decision"] == "pass", r["reason"])
        # 2 duplicate acceptance
        r2 = loop(Fake([SEED, FIXED]), sd("s1"))
        check("duplicate_acceptance_held", r2["status"] == "hold" and r2["reason"] == "duplicate_acceptance", r2["reason"])
        # 3 first-pass accept when already good
        r3 = E.run_loop(Fake([FIXED]), make_spec(), E.AcceptanceStore(sd("s3")))
        check("good_candidate_accepted_without_correction", r3["status"] == "accepted" and len(r3["attempts"]) == 1)
        # 4 tamper / forgery rejection
        for name, tam in (("forged_all_pass", forge_all_pass),
                          ("wrong_script_hash", _mut(lambda r: r.__setitem__("script_sha256", "0" * 64))),
                          ("missing_case_id", _mut(lambda r: r["cases"].pop())),
                          ("duplicate_case_id", _mut(lambda r: r["cases"].append(dict(r["cases"][0])))),
                          ("expected_edited", _mut(lambda r: r["cases"][1].__setitem__("expected", 5))),
                          ("type_confusion_zero_false", _mut(lambda r: [c.__setitem__("actual", False) for c in r["cases"] if c["id"] == "zero_is_a_quantity"])),
                          ("extra_key", _mut(lambda r: r.__setitem__("verdict", "pass"))),
                          ("report_missing", lambda r: None)):
            rr = loop(Fake([SEED, FIXED], tamper=tam), sd("t_" + name))
            check("tamper_rejected:" + name, rr["status"] == "hold" and not os.path.isdir(sd("t_" + name)), rr["reason"])
        rr = loop(Fake([SEED, FIXED], seen="f" * 64), sd("t_seen"))
        check("candidate_changed_on_examiner_side_held", rr["status"] == "hold" and "candidate_changed" in rr["reason"], rr["reason"])
        rr = loop(Fake([SEED, FIXED], certain=False), sd("t_unc"))
        check("uncertain_examiner_held", rr["status"] == "hold" and len(rr["attempts"]) == 0, rr["reason"])
        # 5 retry cap, unchanged, repeat
        v2 = SEED.replace(b"return row", b"return  row")
        v3 = SEED.replace(b"return row", b"return   row")
        a = Fake([SEED, v2, v3, FIXED])
        rr = loop(a, sd("cap"))
        check("retry_cap_three_attempts_then_stop", rr["status"] == "stopped" and rr["reason"] == "budget_exhausted" and len(rr["attempts"]) == 3 and len(a.builds) == 3, rr["reason"])
        rr = loop(Fake([SEED, SEED]), sd("same"))
        check("unchanged_candidate_stops", rr["status"] == "stopped" and rr["reason"] == "unchanged_candidate" and len(rr["attempts"]) == 1, rr["reason"])
        rr = loop(Fake([SEED, v2, SEED]), sd("rep"))
        check("repeated_bad_candidate_stops", rr["status"] == "stopped" and rr["reason"] == "repeated_candidate", rr["reason"])
        # 6 unsafe candidates and baseline mismatch
        for name, src in (("import", b"import os\ndef lookup_stock(rows, store, sku):\n    return None\n"),
                          ("eval", b"def lookup_stock(rows, store, sku):\n    return eval('1')\n"),
                          ("extra_statement", b"X = 1\ndef lookup_stock(rows, store, sku):\n    return None\n")):
            rr = loop(Fake([src]), sd("u_" + name))
            check("unsafe_candidate_held:" + name, rr["status"] == "hold" and rr["reason"].startswith("candidate_unsafe"), rr["reason"])
        rr = loop(Fake([FIXED]), sd("base"))
        check("baseline_must_be_byte_identical", rr["status"] == "hold" and rr["reason"] == "baseline_not_byte_identical", rr["reason"])
        # 7 crashing candidate is a measured semantic red, not a hold
        crash = b"def lookup_stock(rows, store, sku):\n    return rows[99]\n"
        rr = E.run_loop(Fake([crash]), make_spec(), E.AcceptanceStore(sd("crash")), max_corrections=0)
        check("candidate_exception_is_measured_red", rr["status"] == "stopped" and rr["attempts"][0]["decision"] == "fail", rr["reason"])
        # 8 adapter crash is a hold
        class Boom(Fake):
            def build(self, *a):
                raise RuntimeError("x")
        rr = loop(Boom([SEED]), sd("boom"))
        check("builder_crash_held", rr["status"] == "hold" and rr["reason"].startswith("build_error"), rr["reason"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


# ---- Trace replay guard -------------------------------------------------------------------------------------------
# Only the measured trace shipped in this package may be replayed, and only with the two candidate files it names.
# Everything is checked (path, bytes, structure) BEFORE any trace-derived candidate is executed. The trace never
# chooses a path or code: names and SHA256 values below are hardcoded. This is an integrity allowlist, NOT a sandbox:
# the pinned candidates are still run by examine.py as ordinary Python in a temp dir.
TRACE_REL = ("public", "trace.json")
TRACE_SHA256 = "f0571cb75f649dcad0967656ef8f67b97d98e50a3ea416a3be2c55f5760f26db"  # shipped measured trace bytes (LF)
CANDIDATE_PINS = {
    1: ("attempt_1_candidate.py", "c97611a10a1870db07c4718b0c3104fcf7c000b1178aa19831d4cb6b1125e471"),
    2: ("attempt_2_candidate.py", "90012020b0d7ef0b7bb8a26e87a9bd7b6af5233d9159e8c8f83146126d9f7c08"),
}
MAX_TRACE_BYTES, MAX_CAND_BYTES = 100000, 20000
TOP_KEYS = {"attempts", "builder_sessions", "examiner_sessions", "job", "kind", "reason", "schema", "script_sha256",
            "status", "suite_sha256"}
ATT_KEYS = {"attempt", "candidate_file", "candidate_sha256", "cases", "decision", "failed_ids", "input_digest",
            "output_digest"}


class Reject(Exception):
    pass


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _no_dups(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise Reject("duplicate_json_key")
        d[k] = v
    return d


def _safe_read(root, parts, limit):
    """Read a regular, non-symlink file at root/parts (no links anywhere on the path). Returns bytes."""
    root = os.path.abspath(root)
    p = root
    for part in parts:
        p = os.path.join(p, part)
        if os.path.islink(p):
            raise Reject("symlink_rejected:" + part)
    want = os.path.join(os.path.realpath(root), *parts)
    if os.path.normcase(os.path.realpath(p)) != os.path.normcase(want):
        raise Reject("path_redirected:" + parts[-1])
    try:
        st = os.lstat(p)
    except OSError:
        raise Reject("missing_file:" + parts[-1])
    if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
        raise Reject("not_a_small_regular_file:" + parts[-1])
    with open(p, "rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise Reject("file_too_large:" + parts[-1])
    return data


def preflight(arg, root=None, trace_sha=None, cand_pins=None, spec=None):
    """Validate everything; execute nothing. Returns (trace_dict, [candidate_bytes]) or raises Reject."""
    root = D if root is None else root
    trace_sha = TRACE_SHA256 if trace_sha is None else trace_sha
    cand_pins = CANDIDATE_PINS if cand_pins is None else cand_pins
    if not isinstance(arg, str) or not arg or "\x00" in arg:
        raise Reject("bad_path_argument")
    if ".." in re.split(r"[\\/]", arg):
        raise Reject("traversal_rejected")
    if os.path.normcase(os.path.abspath(arg)) != os.path.normcase(os.path.join(os.path.abspath(root), *TRACE_REL)):
        raise Reject("only_the_included_public_trace_is_allowed")
    raw = _safe_read(root, TRACE_REL, MAX_TRACE_BYTES)
    if _sha(raw) != trace_sha:
        raise Reject("trace_bytes_do_not_match_pin")
    try:
        tr = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_dups)
    except (ValueError, UnicodeDecodeError):
        raise Reject("trace_not_valid_json")
    if not isinstance(tr, dict) or set(tr) != TOP_KEYS:
        raise Reject("trace_keys_unexpected")
    if tr["schema"] != "clc-trace/1" or tr["kind"] != "measured_live_trace" or tr["job"] != "stock-lookup":
        raise Reject("trace_identity_unexpected")
    spec = make_spec() if spec is None else spec
    if tr["script_sha256"] != spec["script_sha256"] or tr["suite_sha256"] != spec["suite_sha256"]:
        raise Reject("trace_pins_do_not_match_this_copy")
    at = tr["attempts"]
    if not isinstance(at, list) or not 1 <= len(at) <= len(cand_pins):
        raise Reject("attempts_empty_or_too_many")
    cands = []
    for i, a in enumerate(at, 1):
        if not isinstance(a, dict) or set(a) != ATT_KEYS or a["attempt"] != i or type(a["attempt"]) is not int:
            raise Reject("attempt_malformed:%d" % i)
        name, pin = cand_pins[i]
        if a["candidate_file"] != name or a["candidate_sha256"] != pin:
            raise Reject("candidate_pointer_foreign:%d" % i)
        data = _safe_read(root, (TRACE_REL[0], name), MAX_CAND_BYTES)
        if _sha(data) != pin:
            raise Reject("candidate_bytes_do_not_match_pin:%d" % i)
        cands.append(data)
    return tr, cands


def replay(pre, spec=None):
    """Re-measure each pinned candidate from preflight() output and recompute decisions from real execution."""
    tr, cands = pre
    out, spec = [], make_spec() if spec is None else spec
    decisions = []
    for a, cand in zip(tr["attempts"], cands):
        rep, seen, rc = measure(cand)
        j = E.judge(rep, spec, E.sha(cand), cand)
        out.append(("replay_attempt_%d" % a["attempt"], E.sha(cand) == a["candidate_sha256"] and j["decision"] == a["decision"]
                    and j["failed_ids"] == a["failed_ids"] and j["cases"] == a["cases"], j["decision"]))
        decisions.append(j["decision"])
    acc = bool(decisions) and decisions[-1] == "pass"
    out.append(("trace_status_consistent", bool(decisions) and (tr["status"] == "accepted") == acc and len(decisions) <= 3
                and all(d == "fail" for d in decisions[:-1]), "%s %s" % (tr["status"], decisions)))
    return out


def run_all(trace=None):
    res = []
    if trace is not None:
        try:
            pre = preflight(trace)  # all checks happen before anything is executed
        except Reject as e:
            res = [("trace_rejected", False, str(e))]
            pre = None
        if pre is None:
            return _report(res)
        res = [("trace_preflight_pinned_files_ok", True, "")]
        res += scenarios() + replay(pre)
    else:
        res = scenarios()
    return _report(res)


def _report(res):
    for n, ok, d in res:
        print(("PASS " if ok else "FAIL ") + n + ((" | " + d) if (d and not ok) else ""))
    bad = [n for n, ok, _ in res if not ok]
    print("audit: %d checks, %d failed" % (len(res), len(bad)))
    return res


if __name__ == "__main__":
    if len(sys.argv) > 2:
        print("FAIL usage | at most one argument: public/trace.json")
        sys.exit(2)
    r = run_all(sys.argv[1] if len(sys.argv) > 1 else None)
    sys.exit(0 if r and all(ok for _, ok, _ in r) else 1)
