import unittest
import ratec_analytics


class AnalyticsTests(unittest.TestCase):
    def test_ignores_posts_without_views(self):
        state = {"tiktok": {"posts": [{"cat": "setup"}, {"cat": "pc", "views": 0}]}}
        report = ratec_analytics.analyze(state)
        self.assertEqual(report["posts_analyzed"], 0)
        self.assertEqual(report["total_views"], 0)

    def test_aggregates_categories_and_hooks(self):
        state = {"tiktok": {"posts": [
            {"cat": "perifericos", "gancho": 1, "views": 100, "likes": 10},
            {"cat": "perifericos", "gancho": 1, "views": 200, "likes": 20},
            {"cat": "perifericos", "gancho": 2, "views": 300, "likes": 30},
            {"cat": "monitores", "gancho": 2, "views": 50, "likes": 2},
        ]}}
        report = ratec_analytics.analyze(state, min_samples=3)
        self.assertEqual(report["posts_analyzed"], 4)
        self.assertEqual(report["categories"][0]["name"], "perifericos")
        self.assertTrue(report["categories"][0]["eligible"])
        self.assertEqual(report["categories"][0]["median_views"], 200)
        self.assertAlmostEqual(report["engagement_rate"], 62 / 650)
        self.assertEqual(ratec_analytics._hook_label("0"), "1")
        self.assertEqual(ratec_analytics._hook_label("7"), "8")

    def test_does_not_recommend_tiny_samples(self):
        state = {"tiktok": {"posts": [{"cat": "setup", "gancho": 0, "views": 100}]}}
        report = ratec_analytics.analyze(state)
        self.assertFalse(any(item["eligible"] for item in report["categories"]))
        self.assertIn("faltam amostras", report["suggestions"][0])

    def test_report_does_not_expose_other_state_fields(self):
        state = {"telegram_token": "DO_NOT_PRINT", "tiktok": {"posts": []}}
        output = ratec_analytics.render_markdown(ratec_analytics.analyze(state))
        self.assertNotIn("DO_NOT_PRINT", output)


if __name__ == "__main__":
    unittest.main()
