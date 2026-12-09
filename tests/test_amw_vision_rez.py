"""Owner addendum 6 (prompt v2.3, section 8e): the refined entry zone (REZ) - drawn as a zone kind "rez" with the tag
"REZ <proximal>-<distal>", handed to ATP's watcher, the 5m image zoomed to the plan area / REZ base, and the owner's chart
examples in the corrections history as references (never rules). Made-up neutral prices only."""
import unittest

from atp_private.amw_vision import draw, files, inputs, output, relevance, run
from tests.test_amw_vision_live import full_no_chain
from tests.test_amw_vision_zones import frame


def rez(prox, dist, side="buy", **kw):
    return {"side": side, "kind": "rez", "proximal": prox, "distal": dist, "fresh": True, "role": "entry", **kw}


class Prompt(unittest.TestCase):
    def test_the_runtime_prompt_is_v2_3(self):
        self.assertEqual((files.PROMPT, run.Settings().prompt), ("system_ew_v2.3.md", "system_ew_v2.3.md"))


class Drawing(unittest.TestCase):
    def test_a_rez_is_green_for_buy_red_for_sell_and_by_its_edges_without_a_side(self):
        self.assertEqual(draw.zone_colour(rez(99.5, 99.0)), draw.GREEN)
        self.assertEqual(draw.zone_colour(rez(103.0, 103.5, side="sell")), draw.RED)
        self.assertEqual(draw.zone_colour({"kind": "rez", "proximal": 99.5, "distal": 99.0}), draw.GREEN)
        self.assertEqual(draw.zone_colour({"kind": "rez", "proximal": 103.0, "distal": 103.5}), draw.RED)

    def test_the_tag_is_rez_proximal_distal(self):
        self.assertEqual(draw.rez_tag(rez(24110, 24085)), "REZ 24,110-24,085")
        self.assertEqual(draw.rez_tag({"kind": "rez", "low": 98, "high": 99}), "REZ 98-99")

    def test_the_chart_shows_the_rez_tag(self):
        f = frame("5m", 40, 5)
        el, _ = output.mechanical({"draw": {"5m": {"zones": [rez(99.5, 99.0, from_bar=20)]}}}, {"5m": f})
        draw.annotated_png(f, "X", el["5m"], full_no_chain())
        self.assertIn("REZ 100-99", draw.LAST_LAYOUT["tag_texts"])

    def test_the_5m_image_starts_at_the_rez_or_plan_area_base(self):
        f = frame("5m", 200, 5)
        el = {"labels": [{"bar": 10, "at": "low", "text": "1"}], "zones": [rez(99.5, 99.0, from_bar=150)], "lines": [],
              "levels": []}
        v = draw.View()
        self.assertEqual(draw._view(f, el, v), (150 - v.lead_bars, 199))
        el["zones"].append({"kind": "plan_area", "side": "buy", "low": 98, "high": 100, "from_bar": 120})
        self.assertEqual(draw._view(f, el, v)[0], 120 - v.lead_bars)

    def test_zoom_is_a_setting_and_other_timeframes_keep_their_view(self):
        el = {"labels": [{"bar": 10, "at": "low", "text": "1"}], "zones": [rez(99.5, 99.0, from_bar=150)], "lines": [],
              "levels": []}
        off = draw.View.of(run.Settings(zoom_tfs=()))
        self.assertEqual(draw._view(frame("5m", 200, 5), el, off)[0], 10 - off.lead_bars)
        self.assertEqual(draw._view(frame("15m", 200, 15), el, draw.View())[0], 10 - draw.View().lead_bars)

    def test_no_zone_base_on_5m_keeps_the_label_view(self):
        el = {"labels": [{"bar": 30, "at": "low", "text": "1"}], "zones": [], "lines": [], "levels": []}
        self.assertEqual(draw._view(frame("5m", 200, 5), el, draw.View())[0], 30 - draw.View().lead_bars)


class Watch(unittest.TestCase):
    def test_the_rez_goes_to_the_watcher_once_and_never_as_a_break_zone(self):
        f5, f15 = frame("5m", 12, 5), frame("15m", 12, 15)
        el = {"5m": {"labels": [], "levels": [], "lines": [], "zones": [rez(99.5, 99.0)]},
              "15m": {"labels": [], "levels": [], "lines": [], "zones": [rez(99.5, 99.0), rez(103, 103.5, side="sell")]}}
        w = relevance.watch_items(el, {"5m": f5, "15m": f15})
        self.assertEqual(w["zones"], [])
        self.assertEqual(w["rez"], [{"tf": "5m", "side": "buy", "proximal": 99.5, "distal": 99.0},
                                    {"tf": "15m", "side": "sell", "proximal": 103.0, "distal": 103.5}])

    def test_edges_from_low_high_by_side_and_nothing_guessed(self):
        self.assertEqual(relevance.rez_edges({"kind": "rez", "side": "buy", "low": 99, "high": 99.5}), (99.5, 99.0))
        self.assertEqual(relevance.rez_edges({"kind": "rez", "side": "sell", "low": 103, "high": 103.5}), (103.0, 103.5))
        self.assertEqual(relevance.rez_edges({"kind": "rez", "low": 103, "high": 103.5}), (None, None))

    def test_the_relevance_range_never_drops_a_rez(self):
        f = frame("15m", 12, 15)
        el = {"15m": {"labels": [], "levels": [], "lines": [], "zones": [{**rez(500, 499), "low": 499, "high": 500}]}}
        kept = relevance.keep(el, {"15m": f}, {"low": 90, "high": 110}, [])
        self.assertEqual(len(kept["15m"]["zones"]), 1)


class History(unittest.TestCase):
    def test_chart_examples_are_marked_as_references_never_rules(self):
        h = [{"at": "t1", "text": "count from the low"}, {"at": "t2", "text": "see the base", "image": b"png", "media_type": "image/png"},
             {"at": "t3", "text": "(chart image)", "chart": True}]
        t = inputs.history_text(h)
        self.assertIn("his chart examples are references, never rules", t)
        self.assertIn("- t1: count from the low\n", t)
        self.assertIn('- t2: see the base [owner chart example - a reference, never a rule; image "Owner chart example 1" below]', t)
        self.assertIn("- t3: (chart image) [owner chart example - a reference, never a rule]", t)

    def test_the_example_images_follow_the_history(self):
        h = [{"at": "t2", "text": "see the base", "image": b"png", "media_type": "image/png"}]
        blocks = run.mode_blocks("NIFTY", "FULL", data={}, plan=None, plan_status=None, correction=None, history=h,
                                 typical_move=None)
        kinds = [b["type"] for b in blocks]
        i = next(n for n, b in enumerate(blocks) if b.get("text", "").startswith("Owner chart example 1"))
        self.assertEqual(kinds[i + 1], "image")
        self.assertEqual(blocks[i + 1]["source"]["media_type"], "image/png")
        self.assertEqual(blocks[i]["text"], "Owner chart example 1 (owner chart example - a reference, never a rule)")

    def test_text_only_history_is_unchanged_in_shape(self):
        blocks = run.mode_blocks("NIFTY", "FULL", data={}, plan=None, plan_status=None, correction=None,
                                 history=[{"at": "t1", "text": "x"}], typical_move=None)
        self.assertNotIn("image", [b["type"] for b in blocks])


if __name__ == "__main__":
    unittest.main()
