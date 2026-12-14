import unittest
from datetime import datetime, timezone
from adaptive_risk import decide

NOW = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
BASE = {"VOO": .6, "SGOV": .4}
EVENT = {"event_id":"example", "url":"https://example.org/release",
         "published_utc":"2026-12-14T10:00:00Z",
         "observed_utc":"2026-12-14T11:00:00Z",
         "verified":True, "direction":"adverse", "severity":.8,
         "affected_assets":["VOO"]}

class RiskTests(unittest.TestCase):
    def test_model_order_and_conservation(self):
        results = [decide(m, BASE, [EVENT], NOW, True) for m in "SBG"]
        self.assertGreater(results[0]["shift"], results[1]["shift"])
        self.assertGreater(results[1]["shift"], results[2]["shift"])
        for r in results:
            self.assertAlmostEqual(sum(r["weights"].values()), 1)
            self.assertGreaterEqual(min(r["weights"].values()), 0)
        self.assertEqual(BASE, {"VOO":.6,"SGOV":.4})

    def test_unconfirmed_market(self):
        self.assertIsNone(decide("S",BASE,[EVENT],NOW,False)["weights"])

    def test_future_stale_unverified_and_positive(self):
        for patch in [{"observed_utc":"2026-12-15T11:00:00Z"},
                      {"published_utc":"2026-12-01T10:00:00Z"},
                      {"verified":False},{"direction":"positive"},
                      {"affected_assets":["XLE"]},{"severity":float("nan")}]:
            with self.subTest(patch=patch):
                self.assertEqual(decide("S",BASE,[{**EVENT,**patch}],NOW,True)["weights"],BASE)

    def test_duplicate(self):
        self.assertEqual(decide("B",BASE,[EVENT,EVENT],NOW,True),
                         decide("B",BASE,[EVENT],NOW,True))

    def test_invalid_weights(self):
        with self.assertRaises(ValueError):
            decide("S",{"VOO":2},[],NOW,True)

if __name__ == "__main__":
    unittest.main()
