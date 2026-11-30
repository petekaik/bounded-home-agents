"""python3 panel_loop/test_gates.py: no network, no framework."""
from gates import canary_action, diff_verdict, judge, metrics

T = 1_763_700_000


def batch(p, events, ch="next", v="b2"):
    return {"p": p, "ch": ch, "v": v, "e": events}


# diff gate
ok = {"panel/index.html", "panel/release-notes.json"}
assert diff_verdict(ok, "+ <div>") is None
assert diff_verdict(set(), "") == "no change"
assert diff_verdict({"panel/index.html"}, "").startswith("no release note")
assert "outside" in diff_verdict(ok | {"panel_loop/gates.py"}, "")   # the builder cannot loosen its own gates
assert diff_verdict(ok, "+ const token = 'abcdefgh12345'") == "secret-shaped string in the diff"

# canary verdicts
base = metrics([batch("a", [[T + h * 3600, "boot", 500] for h in range(10)], v="b1")], "next")
hours = [[T + h * 3600, "boot", 520] for h in range(10)]
assert judge(metrics([batch("a", hours)], "next", "b2"), base) == "ok"
assert judge(metrics([batch("a", hours[:1])], "next", "b2"), base) == "wait"
assert judge(metrics([batch("a", hours + [[T, "err", "TypeError: x"]])], "next", "b2"), base).startswith("bad: new JS")
assert judge(metrics([batch("a", [[T + h * 3600, "boot", 9000] for h in range(10)])], "next", "b2"),
             base).startswith("bad: first render")
rc = [[T + h * 3600 + 60, "rc"] for h in range(10)]
assert judge(metrics([batch("a", hours + rc)], "next", "b2"), base).startswith("bad: reconnects")

# a reconnect both panels saw within a minute is the server restarting, not the build
both = [batch("a", hours + rc), batch("b", [[t + 5, k] for t, k in rc], ch="live", v="b1")]
assert metrics(both, "next", "b2")["rc"] == 0 and judge(metrics(both, "next", "b2"), base) == "ok"

assert canary_action("bad: x", 1) == "rollback"
assert canary_action("ok", 23) == "wait" and canary_action("ok", 24) == "promote"
print("panel loop gates ok")
