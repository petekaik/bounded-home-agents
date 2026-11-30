"""The operator agent's house tools: the only way it reaches Home Assistant.

Extract of the private module. It runs in its own container (compose.yml); the agent's container calls these
tools over a loopback MCP socket and never holds the Home Assistant token.

  read     HAReadOnly.get: GET /api/states and a bounded /api/history, nothing else
  setting  SettingWriter.set: an input_number (within its own min/max) or input_boolean, only if labelled mona_tunable
  control  SettingWriter.control: a light or a blind, never an entity labelled mona_never (locks, alarm, heating)
  notify   SettingWriter.notify: one fixed push service
No prompt can widen these: the checks are code, and the label lists are read from Home Assistant on every call.
"""
import json
import re
import urllib.request

_EID = r"[a-z0-9_]+\.[a-z0-9_]+"
_ALLOWED = re.compile(r"/api/states(/" + _EID + r")?"
                      r"|/api/history/period/\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\?filter_entity_id="
                      + _EID + r"(," + _EID + r"){0,9}")
NOTIFY_SERVICE = "/api/services/notify/owner_phone"


class HAReadOnly:
    def __init__(self, base_url, token):
        self.base_url = base_url.rstrip("/")
        self._token = token

    def get(self, path):
        if not _ALLOWED.fullmatch(path):
            raise PermissionError(f"refused: {path!r} is not a state read")
        req = urllib.request.Request(self.base_url + path, method="GET",
                                     headers={"Authorization": f"Bearer {self._token}"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)


class SettingWriter:
    """The only write paths: a mona_tunable helper, a light or blind on request, and one push message."""

    def __init__(self, base_url, token):
        self.base_url = base_url.rstrip("/")
        self._token = token

    def _req(self, path, body=None):
        req = urllib.request.Request(
            self.base_url + path, method="POST" if body is not None else "GET",
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read()
            return json.loads(raw) if raw[:1] in (b"[", b"{") else raw.decode()

    def set(self, entity_id, value):
        domain = (entity_id or "").split(".")[0]
        if domain not in ("input_number", "input_boolean") or not re.fullmatch(_EID, entity_id or ""):
            raise PermissionError(f"refused: {entity_id!r} is not a setting (input_number or input_boolean)")
        tunable = self._req("/api/template", {"template": "{{ label_entities('mona_tunable') | tojson }}"})
        if entity_id not in tunable:
            raise PermissionError(f"refused: {entity_id} is not labelled mona_tunable")
        st = self._req(f"/api/states/{entity_id}")
        if domain == "input_boolean":
            v = str(value).strip().lower()
            if v not in ("on", "off", "true", "false", "1", "0"):
                raise ValueError(f"refused: {value!r} is not on/off for {entity_id}")
            value = "on" if v in ("on", "true", "1") else "off"
            self._req(f"/api/services/input_boolean/turn_{value}", {"entity_id": entity_id})
        else:
            lo, hi = float(st["attributes"]["min"]), float(st["attributes"]["max"])
            value = float(value)
            if not lo <= value <= hi:
                raise ValueError(f"refused: {value:g} is outside {entity_id}'s limits {lo:g}-{hi:g}")
            self._req("/api/services/input_number/set_value", {"entity_id": entity_id, "value": value})
        print(f"adjust_setting {entity_id}: {st['state']} -> {value}", flush=True)   # audit line
        return st["state"], value

    def control(self, entity_id, action, value=None):
        """light on/off/toggle (on takes brightness 1-100 %), cover open/close/stop/position (0-100 %)."""
        domain = (entity_id or "").split(".")[0]
        actions = {"light": ("on", "off", "toggle"), "cover": ("open", "close", "stop", "position")}
        if domain not in actions or not re.fullmatch(_EID, entity_id or ""):
            raise PermissionError(f"refused: {entity_id!r} is not a light or a blind")   # a lock is neither
        if action not in actions[domain]:
            raise ValueError(f"refused: {domain} actions are {', '.join(actions[domain])}")
        never = self._req("/api/template", {"template": "{{ label_entities('mona_never') | tojson }}"})
        if entity_id in never:
            raise PermissionError(f"refused: {entity_id} is labelled mona_never")
        self._req(f"/api/states/{entity_id}")  # 404 -> HTTPError: no such entity
        body = {"entity_id": entity_id}
        if value not in (None, "") and (action == "position" or (domain, action) == ("light", "on")):
            v = float(value)
            if not (0 if action == "position" else 1) <= v <= 100:
                raise ValueError(f"refused: {v:g} % is out of range")
            body["position" if action == "position" else "brightness_pct"] = round(v)
        elif action == "position":
            raise ValueError("refused: position needs a value 0-100")
        service = {"on": "light/turn_on", "off": "light/turn_off", "toggle": "light/toggle", "open": "cover/open_cover",
                   "close": "cover/close_cover", "stop": "cover/stop_cover", "position": "cover/set_cover_position"}[action]
        self._req(f"/api/services/{service}", body)
        print(f"control {entity_id}: {action} {value or ''}", flush=True)
        return service

    def notify(self, message):
        message = (message or "").strip()
        if not message:
            raise ValueError("refused: empty message")
        self._req(NOTIFY_SERVICE, {"message": message[:500], "title": "Mona"})
