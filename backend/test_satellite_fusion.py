"""Regression tests for date, location, seasonal baseline and independent urgent routing."""
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from app.services import satellite as sat

class FusionTest(unittest.TestCase):
    day = datetime(2026,12,1,tzinfo=timezone.utc)

    def setUp(self):
        dates = [f"{year}-{month:02d}" for year in (2023,2024,2025) for month in (1,11,12)]
        rec = dict(lake="Bellandur Lake", category="test", series=[(d,0.2) for d in dates],
                   quality={d:(10,2) for d in dates}, ndci_latest=.2, latest_date=dates[-1],
                   ndci_p75=.2, ndci_median=.2, n_months=len(dates))
        cache = dict(available=True, by_lake={"Bellandur Lake":rec},clean_baseline_p75=.1)
        self.enterContext(patch.object(sat,"_load",return_value=cache))

    def lookup(self, **updates):
        args = dict(latitude=12.9373,longitude=77.6784,captured_at=self.day,
                    reported_at=self.day,issue="algal_bloom")
        args.update(updates)
        return sat.get_satellite_status_for_water_body(None,SimpleNamespace(name="Bellandur Lake"),**args)

    def test_recent_elevated_and_normal(self):
        for value, support in [(1.,True),(-1.,False)]:
            with patch.object(sat,"_recent_lake",return_value=dict(available=True,live_ndci=value,water_pixel_count=20)):
                r=self.lookup()
                self.assertEqual(r["supports_algae_review"],support)
                self.assertGreaterEqual(r["seasonal_months"],6)

    def test_context_cannot_promote(self):
        for args, reason in [
            (dict(longitude=77.),"outside_mapped_lake"),
            (dict(captured_at=None),"capture_time_unknown"),
            (dict(reported_at=self.day+timedelta(days=10)),"historical_photo"),
            (dict(issue="solid_waste"),"issue_outside_algae_check")]:
            with patch.object(sat,"_recent_lake") as lookup:
                result=self.lookup(**args)
                lookup.assert_not_called()
                self.assertFalse(result["supports_algae_review"])
                self.assertEqual(result["review_reason"],reason)

    def test_no_recent_imagery(self):
        with patch.object(sat,"_recent_lake",return_value=None):
            r=self.lookup()
            self.assertFalse(r["supports_algae_review"])
            self.assertEqual(r["mode"],"cached_lake")
            self.assertEqual(r["review_reason"],"recent_lake_observation_unavailable")

if __name__ == "__main__":
    unittest.main()
