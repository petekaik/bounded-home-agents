"""HA responsiveness tools for Mona (read-mostly).

A background prober sends HA a websocket `ping` every PROBE_S seconds and stores the round trip in SQLite
(PERF_DB, default /perf/perf.db). A ping is answered by HA's event loop, so its latency is the delay every
switch press, motion event and voice command also waits through. Stalls (>= STALL_MS) are the thing to hunt.

Tools:
  perf_overview(hours)   percentiles, stall count, how regularly stalls repeat (period), stalls per hour of day
  log_patterns(hours)    HA error log grouped into repeating patterns (numbers/ids stripped) with counts and period
  loop_profile(seconds)  turns HA's asyncio debug on for <= 120 s, then off, and names the jobs that blocked the
                         loop (the method that found the 2026-11-27 map-extractor and ble-collector stalls).
                         The only HA write here: profiler.set_asyncio_debug, always switched back off.
"""
import asyncio, json, os, re, sqlite3, statistics, threading, time, urllib.request
from collections import Counter, defaultdict

PROBE_S, STALL_MS, KEEP_DAYS = 5, 300, 30
_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\.\d+[+-]\d\d:\d\d (\w+) \((\w+)\) \[([^\]]+)\] (.*)")


# --- prober -------------------------------------------------------------
def _db(path):
    c = sqlite3.connect(path, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS probe(ts INTEGER, ms REAL)")
    c.execute("CREATE INDEX IF NOT EXISTS probe_ts ON probe(ts)")
    return c


async def _probe_loop(url, token, path):
    import websockets
    db = _db(path)
    last_prune = 0
    while True:
        try:
            async with websockets.connect(url.replace("http", "ws", 1) + "/api/websocket", max_size=None) as w:
                await w.recv()
                await w.send(json.dumps({"type": "auth", "access_token": token}))
                if json.loads(await w.recv())["type"] != "auth_ok":
                    raise RuntimeError("auth failed")
                i = 0
                while True:
                    i += 1
                    t0 = time.monotonic()
                    await w.send(json.dumps({"id": i, "type": "ping"}))
                    while json.loads(await asyncio.wait_for(w.recv(), 60)).get("id") != i:
                        pass
                    db.execute("INSERT INTO probe VALUES(?,?)", (int(time.time()), (time.monotonic() - t0) * 1000))
                    db.commit()
                    if time.time() - last_prune > 86400:
                        db.execute("DELETE FROM probe WHERE ts < ?", (time.time() - KEEP_DAYS * 86400,))
                        db.commit()
                        last_prune = time.time()
                    await asyncio.sleep(PROBE_S)
        except Exception as e:  # HA restart: record the gap as one long stall, reconnect
            print("perf prober:", repr(e), flush=True)
            await asyncio.sleep(15)


def start_prober(url, token, path):
    threading.Thread(target=lambda: asyncio.run(_probe_loop(url, token, path)), daemon=True).start()


# --- analysis -----------------------------------------------------------
def _period(times, min_n=4):
    """Most common gap (s, rounded to 5) between events if it covers >= 40 % of gaps, else None."""
    gaps = [round((b - a) / 5) * 5 for a, b in zip(times, times[1:]) if b > a]
    if len(gaps) < min_n - 1:
        return None
    gap, n = Counter(gaps).most_common(1)[0]
    return gap if n / len(gaps) >= 0.4 else None


def perf_overview(path, hours=24):
    hours = max(1, min(int(hours), 24 * KEEP_DAYS))
    rows = _db(path).execute("SELECT ts, ms FROM probe WHERE ts >= ? ORDER BY ts",
                             (time.time() - hours * 3600,)).fetchall()
    if len(rows) < 10:
        return "Not enough probe data yet (prober samples every 5 s)."
    ms = sorted(r[1] for r in rows)
    q = lambda p: ms[min(len(ms) - 1, int(p * len(ms)))]
    stalls = [(ts, v) for ts, v in rows if v >= STALL_MS]
    per_hour = Counter(time.localtime(ts).tm_hour for ts, _ in stalls)
    out = [f"{len(rows)} pings in {hours} h: p50 {q(.5):.0f} ms, p95 {q(.95):.0f} ms, p99 {q(.99):.0f} ms, "
           f"max {ms[-1]:.0f} ms. Stalls >= {STALL_MS} ms: {len(stalls)} ({100 * len(stalls) / len(rows):.1f} %)."]
    if stalls:
        p = _period([ts for ts, _ in stalls])
        out.append(f"Stalls repeat every ~{p} s (a polling job is the usual cause)." if p else
                   "No regular stall period.")
        out.append("Worst: " + ", ".join(f"{time.strftime('%d.%m %H:%M:%S', time.localtime(ts))} {v:.0f} ms"
                                         for ts, v in sorted(stalls, key=lambda r: -r[1])[:8]))
        out.append("Stalls per hour: " + ", ".join(f"{h:02d}h {n}" for h, n in sorted(per_hour.items())))
    return "\n".join(out)


def _norm(msg):
    msg = re.sub(r"0x[0-9a-f]+|[0-9a-f]{8,}|\b\d+(\.\d+)?\b", "#", msg, flags=re.I)
    return re.sub(r"<[^<>]{60,}>", "<...>", msg)[:200]


def log_patterns(log_text, hours=24, top=25):
    since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - int(hours) * 3600))
    groups = defaultdict(list)
    for line in log_text.splitlines():
        m = _TS.match(line)
        if not m or m.group(1) < since:
            continue
        ts, level, _thread, logger, msg = m.groups()
        groups[(level, logger, _norm(msg))].append(time.mktime(time.strptime(ts, "%Y-%m-%d %H:%M:%S")))
    if not groups:
        return f"No log lines in the last {hours} h."
    out = []
    for (level, logger, msg), ts in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:top]:
        p = _period(ts)
        out.append(f"{len(ts)}x {level} [{logger}] {msg}"
                   + (f"  (every ~{p} s)" if p else "")
                   + f"  last {time.strftime('%d.%m %H:%M', time.localtime(ts[-1]))}")
    return "\n".join(out)


_JOB = re.compile(r"Job (\w+)|name='([^']+)'|coro=<([\w.]+)\(")
_TOOK = re.compile(r"took (\d+\.\d+) seconds")


def loop_profile_from_log(log_text, since):
    per = defaultdict(list)
    for line in log_text.splitlines():
        m = _TS.match(line)
        if not m or m.group(1) < since or m.group(4) != "asyncio" or "Executing <" not in line:
            continue
        took, job = _TOOK.search(line), _JOB.search(line)
        if took:
            name = next((g for g in job.groups() if g), "?") if job else "?"
            per[name].append(float(took.group(1)))
    if not per:
        return "No callback blocked the event loop for >= 0.1 s in the window. HA was responsive."
    return "\n".join(f"{n}: {len(v)}x, max {max(v):.2f} s, total {sum(v):.2f} s"
                     for n, v in sorted(per.items(), key=lambda kv: -sum(kv[1])))


def loop_profile(url, token, seconds=60):
    seconds = max(15, min(int(seconds), 120))
    hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def call(enabled):
        urllib.request.urlopen(urllib.request.Request(url + "/api/services/profiler/set_asyncio_debug",
                                                      data=json.dumps({"enabled": enabled}).encode(),
                                                      headers=hdr), timeout=30)
    since = time.strftime("%Y-%m-%d %H:%M:%S")
    call(True)
    try:
        time.sleep(seconds)
    finally:
        call(False)  # debug mode slows HA itself: never leave it on
    log = urllib.request.urlopen(urllib.request.Request(url + "/api/error_log", headers=hdr), timeout=30).read()
    return f"{seconds} s window:\n" + loop_profile_from_log(log.decode(errors="replace"), since)


def demo():
    log = ("2026-11-27 22:02:46.881+02:00 WARNING (MainThread) [asyncio] Executing <TimerHandle when=1 "
           "DataUpdateCoordinator.__wrap_handle_refresh_interval(<Job xiaomi_c...5c>>>)> took 9.987 seconds\n"
           "2026-11-27 22:03:06.897+02:00 WARNING (MainThread) [asyncio] Executing <TimerHandle when=2 "
           "DataUpdateCoordinator.__wrap_handle_refresh_interval(<Job xiaomi_c...5c>>>)> took 9.900 seconds\n")
    assert "xiaomi_c: 2x, max 9.99 s" in loop_profile_from_log(log, "2026-11-27 22:00:00")
    assert _period([0, 20, 40, 60, 80]) == 20 and _period([0, 3, 50, 51]) is None
    assert not re.search(r"\d", _norm("Timeout fetching roborock 192.0.2.10 data"))


if __name__ == "__main__":
    demo()
    print("ok")
