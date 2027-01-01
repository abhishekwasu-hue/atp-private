"""Vision live fix 1 (owner review of the first live FULL read): prompt v1.8 (card_mr / details_mr), one line under each
chart, right margin <= 8 % of the shown bars with the tags in the right gutter, daily image 120 bars, intraday window from
the earliest label, no overlapping labels, short tags, two Telegram messages. Made-up neutral prices only."""
import json
import unittest
from datetime import timedelta

from atp_private.amw_vision import draw, frames, output, telegram
from tests.test_amw_vision import T0, answer, candles, plan
from tests.test_amw_vision_live import KB, FakeHttp, read_res


def frame(tf, n, minutes):
    return frames.build(tf, candles(n, minutes), T0 + timedelta(minutes=minutes * (n + 5)), n)


def el(labels=(), levels=(), zones=(), lines=()):
    return {"labels": list(labels), "levels": list(levels), "zones": list(zones), "lines": list(lines)}


def lab(bar, price, text, at="high", degree="current"):
    return {"bar": bar, "price": price, "at": at, "text": text, "degree": degree}


def overlap(a, b):
    return a.x0 < b.x1 and a.x1 > b.x0 and a.y0 < b.y1 and a.y1 > b.y0


class Schema(unittest.TestCase):
    def test_card_mr_is_required_details_optional(self):
        a = answer()
        a.pop("card_mr")
        self.assertIn("card_mr must be a non-empty string", output.check(a))
        self.assertEqual(output.check(answer(details_mr=None)), [])
        self.assertIn("details_mr must be a string", output.check(answer(details_mr=["x"])))


class Text(unittest.TestCase):
    def test_labels_lose_of_suffixes_and_keep_three_words(self):
        self.assertEqual(draw.short_label("(iv of 5)"), "(iv)")
        self.assertEqual(draw.short_label("iii (of 5)"), "iii")
        self.assertEqual(draw.short_label("4 (y)"), "4 (y)")
        self.assertEqual(draw.short_label("a b c d e"), "a b c")

    def test_tags_are_three_words_and_the_price(self):
        self.assertEqual(draw.short_tag("Q5 / deciding 25802.65", "25,803"), "Q5 / deciding 25,803")
        self.assertEqual(draw.short_tag("bar-243 print 26150.55 (unverified)", "26,151"), "bar-243 print 26,151")
        self.assertEqual(draw.short_tag("plan void < 25457.15", "25,457"), "plan void 25,457")
        self.assertEqual(draw.short_tag("SL", "25,802"), "SL 25,802")
        self.assertEqual(draw.short_tag("P1 25999-26007 26,006.60", "26,007"), "P1 26,007")
        self.assertEqual(draw.short_tag("R2 vs R3 25668.15 long words here", "25,668"), "R2 vs R3 25,668")

    def test_one_line_under_the_chart(self):
        col, line = draw.chart_line(answer())
        self.assertEqual(line, "WAIT 60% · Buy 99-100 · SL 98 · T1 104")
        self.assertEqual(col, draw.ACTION_COLOUR["WAIT"])
        a = answer()
        a["q"] = dict(a["q"], plans=[plan(type="B", side="sell", area={"low": 110, "high": 112}),
                                     plan(stop={"price": 97.5}, projections=[105])])
        self.assertEqual(draw.chart_line(a)[1], "WAIT 60% · Buy 99-100 · SL 98 · T1 105")   # plan_ref A; stop first
        a["q"]["plans"] = []
        self.assertEqual(draw.chart_line(a)[1], "WAIT 60% · Buy 99-100")                              # no plan: Q3 (buyer)


class Window(unittest.TestCase):
    def test_margin_is_eight_percent_of_the_shown_bars(self):
        self.assertEqual(draw.margin_bars(250, 8), 20)
        self.assertEqual(draw.margin_bars(50, 8), 4)
        self.assertEqual(draw.margin_bars(10, 8), 2)

    def test_daily_shows_its_last_120_bars_intraday_starts_before_the_earliest_label(self):
        d = frame("1d", 250, 1440)
        self.assertEqual(draw._view(d, el([lab(10, 100, "(A)")])), (130, 249))
        h = frame("1h", 300, 60)
        self.assertEqual(draw._view(h, el([lab(200, 100, "x"), lab(150, 100, "w")])), (144, 299))
        self.assertEqual(draw._view(h, el([lab(150, 100, "w")]), draw.View(lead_bars=3)), (147, 299))

    def test_elements_before_the_window_are_left_out_or_cut(self):
        e = el([lab(5, 1, "a"), lab(50, 1, "b")], zones=[{"low": 1, "high": 2, "from_bar": 3}],
               lines=[{"from_bar": 0, "to_bar": 100, "p0": 0.0, "p1": 100.0}, {"from_bar": 0, "to_bar": 5, "p0": 0, "p1": 5}])
        out = draw.in_view(e, 10)
        self.assertEqual([x["text"] for x in out["labels"]], ["b"])
        self.assertEqual(out["zones"][0]["from_bar"], 10)
        self.assertEqual(len(out["lines"]), 1)
        self.assertEqual((out["lines"][0]["from_bar"], out["lines"][0]["p0"]), (10, 10.0))


class Layout(unittest.TestCase):
    def draw(self, tf="1h", n=60, minutes=60):
        f = frame(tf, n, minutes)
        b = f.bars
        hi = max(x["high"] for x in b)
        e = el([lab(n - 8, b[n - 8]["high"], "x", degree="forming"), lab(n - 8, b[n - 8]["high"], "iii", degree="forming"),
                lab(n - 8, b[n - 8]["high"], "(iv of 5)", degree="forming"), lab(n - 8, b[n - 8]["high"], "3"),
                lab(n - 20, b[n - 20]["low"], "4 (y)", at="low"), lab(n - 20, b[n - 20]["low"], "w", at="low", degree="forming")],
               levels=[{"kind": "invalidation", "price": hi - 1, "text": "plan void < 25457.15 long text here"},
                       {"kind": "deciding", "price": hi - 1.2, "text": "Q5 / deciding 25802.65"},
                       {"kind": "projection", "price": b[-1]["close"], "text": "P1 25999-26007 26,006.60"}],
               zones=[{"side": "buyer", "low": hi - 3, "high": hi - 2, "from_bar": n - 5}])
        png = draw.annotated_png(f, "NIFTY", e, answer())
        self.assertTrue(png.startswith(b"\x89PNG"))
        return draw.LAST_LAYOUT

    def test_no_two_labels_overlap_and_of_suffixes_are_gone(self):
        L = self.draw()
        boxes = L["labels"]
        self.assertEqual(len(boxes), 6)
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                self.assertFalse(overlap(a, b), L["label_texts"])
        self.assertIn("(iv)", L["label_texts"])

    def test_tags_sit_in_the_right_gutter_never_on_candles_or_the_price_tag(self):
        L = self.draw()
        self.assertEqual(len(L["tags"]), 4)
        for t in L["tags"]:
            self.assertGreaterEqual(t.x0, L["axes"].x1)                       # right of the plot: never over a candle
            self.assertLessEqual(t.x1, draw.WIDTH + 1)                       # inside the image
            self.assertFalse(overlap(t, L["price_tag"]))
        for i, a in enumerate(L["tags"]):
            for b in L["tags"][i + 1:]:
                self.assertFalse(overlap(a, b))
        self.assertTrue(all(len(t.split()) <= 4 for t in L["tag_texts"]), L["tag_texts"])

    def test_the_empty_space_right_of_the_last_bar_is_at_most_eight_percent(self):
        for tf, n, m in (("1d", 250, 1440), ("1h", 50, 60), ("15m", 300, 15)):
            L = self.draw(tf, n, m)
            x0, xl, right = L["view"]
            self.assertLessEqual(right - xl, max(2, -(-(xl - x0 + 1) * 8 // 100)), tf)
        self.assertEqual(self.draw("1d", 250, 1440)["view"][0], 130)        # the daily image: its last 120 bars

    def test_one_line_under_the_chart(self):
        self.assertEqual(self.draw()["foot"], "WAIT 60% · Buy 99-100 · SL 98 · T1 104")


class Telegram(unittest.TestCase):
    def test_full_is_the_album_then_one_card_message_with_the_buttons(self):
        http = FakeHttp()
        a = answer(card_mr="निर्णय WAIT 60%\nSL 98 | T1 104", report_mr="old long report")
        out = telegram.send_read(http, "T", "1", read_res(a), mode="FULL", plan_status="NOT_REVIEWED",
                                 cost_line="cost $1.00 · today $1.00 · FULL 1/1 REVISE 0/3 CHECK 0/4", keyboard=KB)
        self.assertEqual([m for m, _, _ in http.sent], ["sendMediaGroup", "sendMessage"])
        text = http.sent[1][1]["text"]
        self.assertTrue(text.startswith("<b>VISION LIVE TEST</b>\n<b>\U0001F3AF Entry: Buy 99\u2013100</b>\nArea basis: x\n"
                                        "\u23F1 When: commitment candle\n<b>\U0001F6D1 SL: 98</b>\n<b>\u2705 T1 104 \u00b7 T2 106</b>"
                                        "\n\nनिर्णय WAIT 60%\nSL 98 | T1 104\n\n<i>FULL"), text)
        self.assertTrue(text.endswith("FULL 1/1 REVISE 0/3 CHECK 0/4</i>"))
        self.assertNotIn("old long report", text)
        self.assertNotIn("Plan A", text)                                     # no plan / option head in the card
        self.assertEqual(json.loads(http.sent[1][1]["reply_markup"]), KB)
        self.assertTrue(out["ok"])

    def test_owner_1_jan_entry_sl_targets_come_first_and_a_separate_stop_shows_the_void_too(self):
        a = answer(card_mr="c")
        p = a["q"]["plans"][0]
        p["stop"] = 97
        block = telegram.action_html(a)
        self.assertIn("SL: 97", block)
        self.assertIn("Plan void: 98", block)
        p["area"] = None
        self.assertEqual(telegram.action_html(a), "")                       # no area: no block, the card alone

    def test_details_sends_the_details_tables(self):
        self.assertEqual(telegram.details_html(answer(details_mr="| a | b |\n|---|---|")), "<pre>| a | b |\n|---|---|</pre>")
        self.assertEqual(telegram.details_html(answer(details_mr=None)), "No details in this read.")

    def test_check_shows_the_card(self):
        http = FakeHttp()
        a = answer(card_mr="CARD LINE")
        telegram.send_check(http, "T", "1", read_res(a), plan_status="APPROVED", trigger="e", cost_line="c")
        self.assertIn("CARD LINE", http.sent[0][1]["text"])


if __name__ == "__main__":
    unittest.main()
