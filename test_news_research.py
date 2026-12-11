import datetime as dt
import unittest

import news_research as n
import research as r


class NewsExperimentTests(unittest.TestCase):
    def setUp(self):
        self.sample = {
            "title": "Federal Reserve issues FOMC statement",
            "url": "https://example.org/fomc",
            "observed_utc": "2026-12-11T17:00:00+00:00",
            "published": "Fri, 11 Dec 2026 17:00:00 GMT",
        }

    def test_classification(self):
        self.assertEqual(n.category_of(self.sample["title"]), "monetary_policy")
        self.assertEqual(n.category_of("New campus opens"), "other")
        self.assertEqual(n.category_of("The Employment Situation"), "employment")

    def test_future_news_cannot_change_past_signal(self):
        self.assertEqual(n.eligible_events([self.sample],"2026-12-10"),[])
        self.assertEqual(len(n.eligible_events([self.sample],"2026-12-11")),1)

    def test_undated_news_does_not_trade(self):
        sample={**self.sample,"observed_utc":None}
        self.assertFalse(n.eligible_events([sample],"2026-12-11"))

    def test_stale_news_has_no_effect(self):
        self.assertFalse(n.eligible_events([self.sample],"2026-12-20"))

    def test_no_news_equal_to_S(self):
        base={"VOO":.25,"SGOV":.35,"BND":.25,"IAU":.15}
        self.assertEqual(n.news_target(base,[]),base)
        self.assertEqual(base["VOO"],.25)

    def test_cautious_model_has_bounded_shift(self):
        base={"VOO":.25,"SGOV":.35,"BND":.25,"IAU":.15}
        result=n.news_target(base,[self.sample])
        self.assertAlmostEqual(result["VOO"],.15)
        self.assertAlmostEqual(result["SGOV"],.45)
        self.assertAlmostEqual(sum(result.values()),1)

    def test_market_reactions_never_backfilled(self):
        days=["2026-12-11","2026-12-14","2026-12-15"]
        market={}
        for i,day in enumerate(days):
            market[day]={"assets":{"VOO":{"adjusted":100+i}}}
        rows=n.classify_and_reactions(market,[self.sample])
        self.assertEqual(rows[0]["first_session"],"2026-12-14")
        self.assertAlmostEqual(rows[0]["voo_return_pct"]["1"],0.9901,places=4)
        self.assertIsNone(rows[0]["voo_return_pct"]["5"])

    def test_existing_models_unchanged(self):
        self.assertEqual(set(r.MODELS),{"M","S","B","G"})
        self.assertNotIn("N",r.MODELS)


if __name__=="__main__":
    unittest.main()
