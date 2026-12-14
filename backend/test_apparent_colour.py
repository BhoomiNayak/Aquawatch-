"""Regression checks for apparent colour on controlled sRGB patches."""
import unittest
import numpy as np
from app.utils.forel_ule import apparent_colour


def patch(rgb):
    return np.full((32, 32, 3), rgb, dtype=np.uint8)


class ApparentColourTest(unittest.TestCase):
    def test_colour_order(self):
        samples = [(40, 80, 175), (50, 104, 82), (84, 56, 20)]
        results = [apparent_colour(patch(rgb)) for rgb in samples]
        indices = [result["fu_index"] for result in results]
        self.assertLess(indices[0], indices[1])
        self.assertLess(indices[1], indices[2])
        self.assertTrue(all(result["fu_quality_score"] is None for result in results))

    def test_mixed_surface(self):
        image = np.vstack([patch((40, 80, 175)), patch((84, 56, 20))])
        self.assertEqual(apparent_colour(image)["status"], "mixed_colours")

    def test_unusable_colour(self):
        for rgb in [(0, 0, 0), (255, 255, 255), (88, 88, 88), (240, 30, 210)]:
            with self.subTest(rgb=rgb):
                self.assertIsNone(apparent_colour(patch(rgb))["fu_index"])


if __name__ == "__main__":
    unittest.main()
