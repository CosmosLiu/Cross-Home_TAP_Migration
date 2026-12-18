import json
import unittest
from pathlib import Path

import yaml

from .adapter import inventory, migrate, rules

SOURCE = """
id: 001
alias: motion
trigger:
  platform: state
  entity_id: binary_sensor.hall_motion
  to: on
  for: 00:01:00
condition:
  - condition: time
    after: 12:30
action:
  service: light.turn_on
  target: {entity_id: light.a}
  data: {brightness_pct: 75}
mode: restart
"""
TARGET = "binary_sensor.entry_radar\nlight.b"


class WebAdapterTests(unittest.TestCase):
    def test_legacy_and_wrapper(self):
        auto = rules(SOURCE)[0]
        result = migrate(json.dumps({"automation": auto}), TARGET)
        migrated, = yaml.safe_load(result["yaml"])
        self.assertEqual(migrated["trigger"]["entity_id"], "binary_sensor.entry_radar")
        self.assertEqual(migrated["trigger"]["to"], "on")
        self.assertEqual(migrated["condition"][0]["after"], "12:30")
        self.assertEqual(migrated["action"]["data"], {"brightness_pct": 75})
        self.assertEqual(migrated["action"]["target"]["entity_id"], "light.b")
        self.assertEqual(migrated["id"], "001")

    def test_offline_example(self):
        folder = Path(__file__).resolve().parents[1] / "examples"
        src = (folder / "automations.yaml").read_text(encoding="utf8")
        dest = (folder / "devices.json").read_text(encoding="utf8")
        result = migrate(src, dest)
        self.assertEqual(len(result["rules"]), 5)
        self.assertEqual(result["count"], 2)
        emitted = yaml.safe_load(result["yaml"])
        self.assertEqual([a["actions"][0]["action"] for a in emitted], ["light.turn_off", "light.turn_on"])
        for auto in emitted:
            self.assertEqual(auto["triggers"][0]["entity_id"], "binary_sensor.new_radar")
            self.assertEqual(auto["actions"][0]["target"]["entity_id"], "light.new_strip")
        self.assertEqual(sum(m["origin"] == "G1" for m in result["mapping"]), 2)

    def test_ambiguity_and_manual_selection(self):
        dest = TARGET + "\nlight.c"
        self.assertEqual(migrate(SOURCE, dest)["yaml"], "")
        self.assertIn("light.c", migrate(SOURCE, dest, {"light.a":"light.c"})["yaml"])
        self.assertEqual(migrate(SOURCE, dest, {"light.a":""})["count"], 0)
        self.assertIn("light.a", migrate(SOURCE, dest+"\nlight.a")["yaml"])
        with self.assertRaises(ValueError):
            migrate(SOURCE, dest, {"light.a":"fan.bad"})

    def test_unresolved_component(self):
        unknown = TARGET+"\nbinary_sensor.zz"
        data = migrate(SOURCE, unknown)
        self.assertEqual([m["status"] for m in data["mapping"]], ["unresolved_semantics","replace"])
        self.assertFalse(data["count"])
        self.assertTrue(migrate(SOURCE, unknown, {"binary_sensor.hall_motion":"binary_sensor.zz"})["count"])

    def test_joint_capabilities(self):
        source = json.dumps([rules(SOURCE)[0], rules(SOURCE.replace("001","002").replace("turn_on","turn_off"))[0]])
        dest = json.dumps(["binary_sensor.entry_motion",
                           {"entity_id":"light.b","capabilities":{"actions":["turn_on"]}},
                           {"entity_id":"light.c","capabilities":{"actions":["turn_on","turn_off"]}}])
        data = migrate(source, dest)
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["yaml"].count("light.c"), 2)
        with self.assertRaises(ValueError):
            migrate(source, dest, {"light.a":"light.b"})

    def test_matching_and_anchors(self):
        auto = rules(SOURCE)[0]
        auto["action"]["target"]["entity_id"] = ["light.a", "light.c"]
        data = migrate(json.dumps(auto), TARGET+"\nlight.c")
        self.assertEqual(yaml.safe_load(data["yaml"])[0]["action"]["target"]["entity_id"], ["light.b", "light.c"])
        with self.assertRaises(ValueError):
            migrate(json.dumps(auto), TARGET, {"light.a":"light.b","light.c":"light.b"})

    def test_no_partial_output(self):
        for edit in ["device_id: xyz", "area_id: kitchen", "entity_id: '{{ example }}'", "entity_id: all", ""]:
            with self.subTest(edit=edit):
                data = migrate(SOURCE.replace("entity_id: light.a", edit), TARGET)
                self.assertEqual(data["count"], 0)
                self.assertTrue(data["rules"][0]["reason"])
        self.assertFalse(migrate(SOURCE,"light.b")["yaml"])

    def test_invalid_configuration(self):
        for bad in ("", "[]", "trigger: []", "a: &x [*x]", "a: !secret key", SOURCE+"alias: duplicate"):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                rules(bad)
        for bad in ("light.b\nlight.b", "no_domain", "devices: []", '[{"device_id":"xx"}]'):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                inventory(bad)

    def test_states_export(self):
        text = '[{"entity_id":"binary_sensor.xx","attributes":{"device_class":"motion","friendly_name":"玄关"}}]'
        self.assertEqual(inventory(text)["binary_sensor.xx"]["kind"], "motion_sensor")


if __name__ == "__main__":
    unittest.main()
