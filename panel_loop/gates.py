"""The panel loop's two decisions that no model makes: may a builder diff ship, and is a canary good.

Extract of the private loop (an hourly job on a Mac that builds, gates, canaries and promotes a wall-panel page).
Only the pure logic is here; GitHub, deploy and telemetry plumbing are left out.
"""
import re
from collections import Counter
from statistics import median

CANARY_H, CANARY_MIN_ACTIVE_H = 24, 8
NOTES = "panel/release-notes.json"   # every build adds a release note, newest first
ALLOWED = {"panel/index.html", NOTES, "docs/panel.md"}   # all a builder diff may touch
SECRET = re.compile(r"eyJ[A-Za-z0-9_-]{20,}|\b[a-f0-9]{40,}\b|(token|password|secret)\s*[:=]\s*['\"][^'\"]{8,}", re.I)


def diff_verdict(changed, diff):
    """None if the builder's diff may go on to checks.sh, else why not. The builder cannot edit this file."""
    if not changed:
        return "no change"
    if NOTES not in changed:
        return f"no release note in {NOTES}"
    if changed - ALLOWED:
        return f"touched files outside {sorted(ALLOWED)}: {sorted(changed - ALLOWED)}"
    if SECRET.search(diff):
        return "secret-shaped string in the diff"
    return None


def metrics(batches, ch=None, version=None):
    """Telemetry batches {ch, v, p: panel, e: [[ts, kind, arg...]]} -> the numbers the canary is judged on."""
    m = {"active_h": set(), "boots": [], "errors": Counter(), "rc": 0}
    # a reconnect another panel also had within a minute is the server or the network going away, not this build
    rcs = sorted((e[0], b["p"]) for b in batches for e in b["e"] if len(e) > 1 and e[1] == "rc")
    shared = {(t, p) for t, p in rcs if any(q != p and abs(u - t) <= 60 for u, q in rcs)}
    for b in batches:
        if (ch and b["ch"] != ch) or (version and b["v"] != version):
            continue
        for e in b["e"]:
            ts, kind, a = e[0], e[1], e[2] if len(e) > 2 else ""
            m["active_h"].add(int(ts // 3600))
            if kind == "boot":
                m["boots"].append(a)
            elif kind == "err":
                m["errors"][str(a)[:120]] += 1
            elif kind == "rc" and (ts, b["p"]) not in shared:
                m["rc"] += 1
    m["active_h"] = len(m["active_h"])
    m["render_ms"] = median(m["boots"]) if m["boots"] else None
    m["rc_per_h"] = m["rc"] / m["active_h"] if m["active_h"] else 0.0
    return m


def judge(canary, base):
    """'bad: why' / 'ok' / 'wait' for a canary against the same channel's previous 7 days."""
    new = [e for e in canary["errors"] if e not in base["errors"]]
    if new:
        return "bad: new JS error " + new[0]
    if canary["active_h"] >= 4 and canary["rc_per_h"] > 2 * base["rc_per_h"] + 0.5:
        return f"bad: reconnects {canary['rc_per_h']:.2f}/h vs {base['rc_per_h']:.2f}/h before"
    if canary["render_ms"] and base["render_ms"] and canary["render_ms"] > base["render_ms"] * 1.25 + 50:
        return f"bad: first render {canary['render_ms']:.0f} ms vs {base['render_ms']:.0f} ms before"
    if canary["active_h"] < CANARY_MIN_ACTIVE_H or not canary["boots"]:
        return "wait"
    return "ok"


def canary_action(verdict, age_h):
    """What the hourly tick does with a verdict: a bad canary rolls back at once, a good one waits out 24 h."""
    if verdict.startswith("bad"):
        return "rollback"      # re-ship the previous release, close the PR, label the issue failed
    if verdict == "ok" and age_h >= CANARY_H:
        return "promote"       # merge the PR, ship to the live panel, watch the live channel for another 24 h
    return "wait"
