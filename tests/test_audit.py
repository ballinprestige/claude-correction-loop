"""Run: python -I -B tests/test_audit.py   (stdlib unittest; no network, no model)."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import importlib.util
s = importlib.util.spec_from_file_location("audit", os.path.join(os.path.dirname(HERE), "audit.py"))
audit = importlib.util.module_from_spec(s)
s.loader.exec_module(audit)
E = audit.E


class T(unittest.TestCase):
    def test_every_audit_scenario(self):
        for name, ok, detail in audit.scenarios():
            self.assertTrue(ok, name + " " + detail)

    def test_strict_eq_distinguishes_zero_false_none(self):
        self.assertFalse(E.strict_eq(0, False))
        self.assertFalse(E.strict_eq(0, None))
        self.assertTrue(E.strict_eq({"a": 0}, {"a": 0}))

    def test_static_check_rejects_imports(self):
        self.assertTrue(E.static_check(b"import os\ndef f():\n    pass\n", "f"))
        self.assertFalse(E.static_check(b"def f():\n    return 1\n", "f"))


import hashlib, json, tempfile, shutil


def _h(b):
    return hashlib.sha256(b).hexdigest()


class TraceGuard(unittest.TestCase):
    """Safe dummy data in a temp dir; measure() is replaced so any execution attempt fails the test."""
    SPEC = {"script_sha256": "a" * 64, "suite_sha256": "b" * 64}

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="guard_")
        self.pub = os.path.join(self.tmp, "public")
        os.mkdir(self.pub)
        self.c1, self.c2 = b"# dummy one\n", b"# dummy two\n"
        self.pins = {1: ("attempt_1_candidate.py", _h(self.c1)), 2: ("attempt_2_candidate.py", _h(self.c2))}
        self.executed = []
        self._m = audit.measure
        audit.measure = lambda c: self.executed.append(c) or (_ for _ in ()).throw(AssertionError("executed"))
        self.write_all()

    def tearDown(self):
        audit.measure = self._m
        shutil.rmtree(self.tmp, ignore_errors=True)

    def trace(self, **kw):
        t = {"schema": "clc-trace/1", "kind": "measured_live_trace", "job": "stock-lookup", "status": "accepted",
             "reason": "x", "builder_sessions": 2, "examiner_sessions": 2, **self.SPEC,
             "attempts": [{"attempt": i, "candidate_file": self.pins[i][0], "candidate_sha256": self.pins[i][1],
                           "cases": [], "decision": "fail", "failed_ids": [], "input_digest": "", "output_digest": ""}
                          for i in (1, 2)]}
        t.update(kw)
        return json.dumps(t).encode()

    def write_all(self, raw=None):
        raw = raw if raw is not None else self.trace()
        self.raw = raw
        for n, b in (("trace.json", raw), ("attempt_1_candidate.py", self.c1), ("attempt_2_candidate.py", self.c2)):
            with open(os.path.join(self.pub, n), "wb") as f:
                f.write(b)

    def pre(self, arg=None, raw=None, pins=None):
        return audit.preflight(arg if arg is not None else os.path.join(self.pub, "trace.json"), root=self.tmp,
                               trace_sha=_h(self.raw if raw is None else raw), cand_pins=pins or self.pins, spec=self.SPEC)

    def rejects(self, *a, **k):
        with self.assertRaises(audit.Reject):
            self.pre(*a, **k)
        self.assertEqual(self.executed, [])

    def test_good_dummy_passes_preflight_without_executing(self):
        tr, cands = self.pre()
        self.assertEqual(cands, [self.c1, self.c2])
        self.assertEqual(self.executed, [])

    def test_foreign_and_traversal_paths(self):
        other = os.path.join(self.tmp, "other.json")
        shutil.copy(os.path.join(self.pub, "trace.json"), other)
        self.rejects(arg=other)
        self.rejects(arg=os.path.join(self.pub, "..", "public", "trace.json"))
        self.rejects(arg="")
        self.rejects(arg=os.path.join(self.pub, "attempt_1_candidate.py"))

    def test_tampered_trace_or_candidate_bytes(self):
        self.write_all(self.raw + b" ")
        self.rejects(raw=self.raw[:-1])
        self.write_all()
        with open(os.path.join(self.pub, "attempt_2_candidate.py"), "ab") as f:
            f.write(b"import os\n")
        self.rejects()

    def test_foreign_pointer_and_wrong_numbers(self):
        for kw in ({"attempts": [{**json.loads(self.raw)["attempts"][0], "candidate_file": "../evil.py"}]},
                   {"attempts": [{**json.loads(self.raw)["attempts"][0], "attempt": 2}]},
                   {"attempts": [{**json.loads(self.raw)["attempts"][0], "candidate_sha256": "0" * 64}]},
                   {"attempts": []}, {"job": "other"}, {"extra": 1}, {"script_sha256": "c" * 64}):
            raw = self.trace(**kw)
            self.write_all(raw)
            self.rejects(raw=raw)

    def test_duplicate_key_and_garbage(self):
        for raw in (b"{", b"[]", b'{"a":1,"a":2}', b""):
            self.write_all(raw)
            self.rejects(raw=raw)

    def test_symlink_rejected(self):
        os.remove(os.path.join(self.pub, "attempt_1_candidate.py"))
        try:
            os.symlink(os.path.join(self.pub, "attempt_2_candidate.py"), os.path.join(self.pub, "attempt_1_candidate.py"))
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable here")
        self.rejects()

    def test_public_entry_rejects_foreign_trace_before_scenarios(self):
        res = audit.run_all(os.path.join(self.pub, "trace.json"))
        self.assertEqual([n for n, ok, _ in res], ["trace_rejected"])
        self.assertFalse(res[0][1])


if __name__ == "__main__":
    unittest.main()
