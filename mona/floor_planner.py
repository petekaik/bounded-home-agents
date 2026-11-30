"""Floor-heating planner: learn the floor's thermal response, buy the cheapest 15-minute heating slots that still
meet the comfort and drying goals. Extract of the private module (Home Assistant I/O left out).

Model (15-min steps, first order, least squares on 14 days of history):
    dT = a*u + b*(T_room - T_floor) + c*(T_out - T_floor) + d
  u = share of the step the heater drew power. a = heating gain, b = coupling to the room, c = to outside.
  The fit's RMSE, doubled, is the safety margin on every goal.

Plan: simulate with no extra heating; at the first missed goal add the slot before it with the lowest
price / effect-on-that-goal, re-simulate, repeat. Re-planned every 15 min; refitted daily and when the next
day's spot prices are published. The only output is a plan sensor: a Home Assistant automation applies it and
falls back to its own price rules when the plan is older than 40 minutes.
"""
import math
from datetime import datetime, timedelta, timezone

STEP = 900  # s
DEFAULT = {"a": 0.25, "b": 0.03, "c": 0.002, "d": 0.0, "rmse": 0.15, "n": 0}

# --- model ---------------------------------------------------------------
def _solve(A, y):
    """Least squares via normal equations + Gaussian elimination (4 unknowns, no numpy)."""
    n = len(A[0])
    M = [[sum(r[i] * r[j] for r in A) for j in range(n)] + [sum(r[i] * v for r, v in zip(A, y))] for i in range(n)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(M[k][i]))
        M[i], M[p] = M[p], M[i]
        if abs(M[i][i]) < 1e-12:
            return None
        for k in range(n):
            if k != i:
                f = M[k][i] / M[i][i]
                M[k] = [x - f * z for x, z in zip(M[k], M[i])]
    return [M[i][n] / M[i][i] for i in range(n)]


def fit(rows):
    """rows: [(T_floor, T_room, T_out, u, T_floor_next)]. Returns model dict, DEFAULT if unphysical."""
    A = [[u, tr - tf, to - tf, 1.0] for tf, tr, to, u, _ in rows]
    y = [nxt - tf for tf, _, _, _, nxt in rows]
    s = _solve(A, y) if len(rows) > 50 else None
    if not s or s[0] <= 0 or s[1] < 0 or s[2] < -0.001:
        return dict(DEFAULT)
    a, b, c, d = s
    res = [yy - (a * r[0] + b * r[1] + c * r[2] + d) for r, yy in zip(A, y)]
    return {"a": a, "b": b, "c": max(c, 0.0), "d": d, "rmse": math.sqrt(sum(r * r for r in res) / len(res)),
            "n": len(rows)}


def step(m, tf, tr, to, u):
    return tf + m["a"] * u + m["b"] * (tr - tf) + m["c"] * (to - tf) + m["d"]


def simulate(m, t0, slots, on, eco):
    """slots: [(start_dt, price, T_room, T_out)]; on: set of indexes. Thermostat heats below eco on its own."""
    tf, out = t0, []
    for i, (_, _, tr, to) in enumerate(slots):
        u = 1.0 if (i in on or tf < eco) else 0.0
        out.append(tf)
        tf = step(m, tf, tr, to, u)
    return out


def plan(m, t0, slots, goals, eco, cheap_below):
    """goals: [(index, min_temp)]. Returns (set of on-indexes, predicted floor temps)."""
    on = {i for i, s in enumerate(slots) if s[1] < cheap_below}
    margin = m["rmse"] * 2
    for _ in range(len(slots)):
        traj = simulate(m, t0, slots, on, eco)
        miss = next(((i, need) for i, need in goals if traj[i] < need + margin), None)
        if not miss:
            break
        gi, need = miss
        best, best_score = None, None
        for j in range(gi):
            if j in on:
                continue
            gain = simulate(m, t0, slots, on | {j}, eco)[gi] - traj[gi]
            if gain > 1e-4:
                score = max(slots[j][1], 0.001) / gain
                if best_score is None or score < best_score:
                    best, best_score = j, score
        if best is None:  # goal unreachable from here (too late): heat what is left before it and move on
            on |= set(range(gi)) - on
            goals = [g for g in goals if g[0] != gi]
            continue
        on.add(best)
    return on, simulate(m, t0, slots, on, eco)


def goals_for(slots, target, house_in_use, tz):
    if not house_in_use:
        return []
    g = []
    for i, (t, *_rest) in enumerate(slots):
        lt = t.astimezone(tz)
        h = lt.hour + lt.minute / 60
        ev = 19 if lt.weekday() >= 5 else 18
        if 6.75 <= h < 7.5 or ev <= h < ev + 4:
            g.append((i, target))
    return g



def demo():
    true = {"a": 0.3, "b": 0.04, "c": 0.003, "d": 0.0}
    rows, tf = [], 21.0
    for k in range(400):
        u = 1.0 if k % 24 < 4 else 0.0
        tr, to = 23.0, -5.0 + (k % 96) / 20
        nxt = step(true, tf, tr, to, u)
        rows.append((tf, tr, to, u, nxt))
        tf = nxt
    m = fit(rows)
    assert abs(m["a"] - 0.3) < 1e-6 and abs(m["b"] - 0.04) < 1e-6, m
    t0 = datetime(2026, 11, 30, 0, 0, tzinfo=timezone.utc)
    slots = [(t0 + timedelta(seconds=STEP * i), 0.20 if i < 12 else 0.05, 23.0, -5.0) for i in range(40)]
    on, traj = plan(m, 21.0, slots, [(30, 24.0)], 20.0, 0.0)
    assert traj[30] >= 24.0 and all(i >= 12 for i in on), (sorted(on), traj[30])  # used only the cheap slots
    assert plan(m, 21.0, slots, [], 20.0, 0.0)[0] == set()  # no goals, nothing bought


if __name__ == "__main__":
    demo()
    print("ok")
