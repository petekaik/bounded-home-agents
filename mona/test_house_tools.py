"""python3 operator/test_house_tools.py: the refusals, against a fake Home Assistant. No network."""
from house_tools import HAReadOnly, SettingWriter


class FakeHA(SettingWriter):
    def __init__(self):
        super().__init__("http://192.0.2.10:8123", "test")
        self.calls = []

    def _req(self, path, body=None):
        if path == "/api/template":
            return ["input_number.light_timeout"] if "mona_tunable" in body["template"] else ["light.mona_never_demo"]
        if path.startswith("/api/states/"):
            return {"state": "5", "attributes": {"min": 1, "max": 30}}
        self.calls.append((path, body))


def refused(f, *a):
    try:
        f(*a)
    except (PermissionError, ValueError) as e:
        return str(e).startswith("refused")
    return False


w = FakeHA()
assert refused(w.control, "lock.front_door", "off")          # locks are not a controllable domain
assert refused(w.control, "alarm_control_panel.house", "off")
assert refused(w.control, "light.mona_never_demo", "on")     # labelled mona_never
assert refused(w.set, "input_number.other", 3)               # not labelled mona_tunable
assert refused(w.set, "input_number.light_timeout", 99)      # outside its own max
assert refused(w.set, "switch.heater", "on")
assert refused(HAReadOnly("http://192.0.2.10:8123", "t").get, "/api/services/lock/unlock")
assert refused(HAReadOnly("http://192.0.2.10:8123", "t").get, "/api/config")
assert w.calls == []                                          # none of the above reached a service
w.set("input_number.light_timeout", 10)
w.control("light.hall", "on", 40)
assert w.calls == [("/api/services/input_number/set_value", {"entity_id": "input_number.light_timeout", "value": 10.0}),
                   ("/api/services/light/turn_on", {"entity_id": "light.hall", "brightness_pct": 40})]
print("operator refusals ok")
