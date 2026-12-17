#!/usr/bin/env python3
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import main
from caption_generator import (
    IG_FEED_WINDOW,
    IG_HASHTAG_LIMIT,
    finish_caption,
    generate_caption,
    humanize_caption,
)


class InstagramCaptionSkillTests(unittest.TestCase):
    def test_humanize_strips_em_dash_zero_width_and_english_slop(self):
        raw = "Stop scrolling\u200b for this 1.00 ct oval \u2014 follow for more"
        cleaned = humanize_caption(raw, "en")
        self.assertNotIn("\u200b", cleaned)
        self.assertNotIn("\u2014", cleaned)
        self.assertNotIn("Stop scrolling", cleaned)
        self.assertNotIn("follow for more", cleaned)
        self.assertIn("1.00 ct oval", cleaned)
        self.assertIn(",", cleaned)

    def test_humanize_keeps_arabic_and_urdu_joining_marks(self):
        raw = "وصف\u200cفاخر"
        self.assertIn("\u200c", humanize_caption(raw, "ar"))

    def test_instagram_caps_hashtags_at_five_and_keeps_product_tags(self):
        source = {
            "sku": "100",
            "product_name": "1.00 Ct Fancy Yellow Oval Diamond Ring",
            "details": "Sku - 100\nWeight - 1.00\nColour - Fancy Yellow\nShape - Oval",
            "instagram_caption": "A 1.00 ct fancy yellow oval diamond ring.",
            "hashtags": "#diamond #jewellery #viral #fyp #explore #instagood",
            "lang_captions": {},
            "lang_hashtags": {},
            "product_link": "",
        }
        account = {"primary_language": "en-GB", "account_name": "Colour Diam"}
        caption = main.build_caption({"platform": "instagram"}, source, account)
        tags = [token for token in caption.split() if token.startswith("#")]
        self.assertLessEqual(len(tags), IG_HASHTAG_LIMIT)
        self.assertIn("#Oval", caption)
        self.assertIn("#FancyYellow", caption)
        self.assertIn("#Ring", caption)
        self.assertNotIn("#viral", caption)
        self.assertNotIn("#fyp", caption)

    def test_instagram_first_line_fits_feed_window(self):
        long_title = (
            "1.21 Ct Light Green Yellow Marquise Diamond VVS2 GIA Natural "
            "Certified Loose Stone with extra words that overflow the feed"
        )
        source = {
            "sku": "8717",
            "product_name": long_title,
            "details": long_title,
            "instagram_caption": long_title,
            "hashtags": "#diamond",
            "lang_captions": {},
            "lang_hashtags": {},
            "product_link": "",
        }
        account = {"primary_language": "en-GB", "account_name": "Colour Diam"}
        caption = main.build_caption({"platform": "instagram"}, source, account)
        first = caption.split("\n", 1)[0]
        self.assertLessEqual(len(first), IG_FEED_WINDOW)
        self.assertTrue(first)
        self.assertFalse(first.startswith("#"))

    def test_youtube_caption_still_matches_instagram_after_lint(self):
        source = {
            "sku": "298",
            "instagram_caption": "Sparkling yellow diamond ring",
            "youtube_shorts_caption": "Different YouTube caption",
            "facebook_caption": "Facebook copy",
            "hashtags": "#diamond #jewellery",
            "lang_captions": {},
            "lang_hashtags": {},
            "product_link": "",
            "product_name": "Fancy Yellow Diamond Ring",
        }
        account = {"primary_language": "en-GB", "account_name": "Colour Diam"}
        ig = main.build_caption({"platform": "instagram"}, source, account)
        yt = main.build_caption({"platform": "youtube"}, source, account)
        self.assertEqual(yt, ig)
        tags = [token for token in ig.split() if token.startswith("#")]
        self.assertLessEqual(len(tags), IG_HASHTAG_LIMIT)

    def test_facebook_keeps_more_than_five_hashtags(self):
        source = {
            "sku": "100",
            "product_name": "1.00 Ct Fancy Yellow Oval Diamond Ring",
            "details": "Sku - 100\nWeight - 1.00\nColour - Fancy Yellow\nShape - Oval",
            "lang_captions": {},
            "lang_hashtags": {},
            "hashtags": "#diamond",
            "product_link": "",
        }
        account = {"primary_language": "en-GB", "account_name": "Colour Diam"}
        caption = main.build_caption({"platform": "facebook"}, source, account)
        tags = [token for token in caption.split() if token.startswith("#")]
        self.assertGreater(len(tags), IG_HASHTAG_LIMIT)

    def test_finish_caption_moves_tags_below_the_body(self):
        polished = finish_caption(
            "#ColourDiam A 1.00 ct oval ring\n#viral #Oval",
            "instagram",
            "en",
        )
        body, rest = polished.split("\n\n", 1)
        self.assertTrue(body.startswith("A 1.00"))
        self.assertNotIn("#viral", polished)
        self.assertIn("#Oval", rest)

    def test_generated_english_caption_has_no_em_dash(self):
        caption = generate_caption(
            {"title": "Oval Diamond Ring", "description": "1.00 ct fancy yellow"},
            "Colour Diam",
            "en-GB",
        )
        self.assertNotIn("\u2014", caption)
        self.assertNotIn("\u2013", caption)


if __name__ == "__main__":
    unittest.main()
