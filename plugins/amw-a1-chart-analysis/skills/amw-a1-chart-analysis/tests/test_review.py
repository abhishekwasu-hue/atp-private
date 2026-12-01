"""Regression for incomplete coverage and unreliable screenshot anchors."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from review import review


class ScreenshotReview(unittest.TestCase):
    def test_wick_and_overlay(self):
        spec = {"plot":[0,0,89,29],"sections":[
            {"x":[0,29],"observation":"early"},
            {"x":[30,59],"observation":"middle"},
            {"x":[60,89],"observation":"recent"}],
            "clean_source":True,"candle_colors":[[220,30,50]],
            "anchors":[{"label":"A","pixel":[70,18],"side":"low"},
                       {"label":"B","pixel":[74,18],"side":"low"}]}
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/"source.png"
            image = Image.new("RGB",(90,30))
            ImageDraw.Draw(image).line((70,12,70,18),fill=(220,30,50))
            image.save(source)
            result = review(source,spec)
            self.assertEqual(result["annotation_eligible"],["A"])
            self.assertFalse(result["allow_exact_wave_measurements"])
            self.assertEqual(review(source,spec|{"clean_source":False})["annotation_eligible"],[])
            with self.assertRaises(ValueError):
                review(source,spec|{"sections":spec["sections"][1:]})
