import unittest
from copy import deepcopy

import learning
import zone_watch
from test_forward import END, view


class ZoneTests(unittest.TestCase):
    def test_turn_must_be_inside_and_directional(self):
        z = zone_watch.zones([[i, 100, 101, 99, 100] for i in range(20)])
        self.assertIsNotNone(z)
        self.assertEqual(zone_watch.touch(z, 99.1, 99.2), 1)
        self.assertEqual(zone_watch.touch(z, 100.9, 100.8), -1)
        self.assertEqual(zone_watch.touch(z, 99.2, 99.1), 0)
        self.assertEqual(zone_watch.touch(z, 98, 99.2), 0)

    def test_off_cycle_fill_and_comparison_do_not_change_primary(self):
        v = view()
        state = v["book"]
        b = learning.new_book(state)
        q = v["assets"]["XAUUSD"]
        for r in q["bars"]["M5"]["candles"]:
            r[1:] = [100, 101, 99, 100]

        def scan(offset, price):
            state["at"] = END + offset
            q.update(ts=state["at"], bid=price - 0.01, ask=price + 0.01)
            before = deepcopy(v)
            learning.advance(b, v, False)
            learning.advance(b, v, False)
            self.assertEqual(v, before)

        scan(70, 99.03)
        scan(130, 99.07)
        w = b["zones"]
        p = w["open"]["XAUUSD"]
        self.assertEqual(p["opened"], END + 130)
        self.assertEqual(p["stop"], 98)
        scan(240, 99.5)
        scan(310, 100)
        scan(370, 100.5)
        self.assertFalse(w["open"])
        self.assertEqual(len(w["closed"]), 1)
        self.assertGreater(p["net"], p["waitNet"])
        self.assertEqual(p["reason"], "Target")
