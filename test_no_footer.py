"""فوتر فقط دست AIDA Assistant است؛ ماشین اینستا هیچ فوتر نمی‌سازد.

حتی بچ قدیمی با footer_html و تکهٔ footer روشن باید بدون فوتر خروجی بدهد.
اجرا: python test_no_footer.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from insta_lab import caption, config
from insta_lab.insta import prepare
from insta_lab.rules import compose_caption, norm_caption_pieces

MARK = "OLD_FOOTER_MARK"

# ۱) set_footer و بچ قدیمی در env_config نادیده گرفته می‌شوند.
caption.set_footer(MARK)
assert caption.footer_text() == ""
config.env_config({"footer_html": MARK, "footer": MARK, "brand_tag": ""})
assert caption.footer_text() == ""

post = {"shortcode": "NF1", "caption": "Rain title #AnimeArt",
        "hashtags": ["AnimeArt"], "media_items": [{"url": "x", "type": "photo"}]}

# ۲) مسیر تکه‌ها: footer_html + editor/layout/pieces فوتر روشن.
out = prepare(post, {
    "source_fields": {"text": True, "hashtags": True},
    "caption_editor": {"title": "keep", "hashtags": "keep", "footer": "keep"},
    "caption_layout": {"order": ["title", "hashtags", "footer"], "gap": 1},
    "caption_pieces": {"footer": {"keep": True, "emoji": "🔗", "label": MARK}},
    "footer_html": MARK, "brand_tag": ""})
assert out["ready"] and MARK not in out["caption"], out
assert "#AnimeArt" in out["caption"], out

# ۳) مسیر only_tags و مسیر سادهٔ قدیمی.
out = prepare(post, {"only_tags": True, "footer_html": MARK, "brand_tag": ""})
assert MARK not in out["caption"], out
out = prepare(post, {"footer_html": MARK, "brand_tag": ""})
assert MARK not in out["caption"], out

# ۴) compose_caption مستقیم با آرگومان footer قدیمی.
direct = compose_caption(post, {"caption_layout": {"order": ["title", "footer"]}},
                         footer=MARK, hashtags=["#AnimeArt"])
assert MARK not in direct, direct
assert "footer" not in norm_caption_pieces({"footer": {"keep": True}})

# ۵) build_caption قدیمی با layout فوتر.
caption.set_caption_cfg({"layout": ["title", "hashtags", "footer"]})
caption.set_footer(MARK)
assert MARK not in caption.build_caption("Rain title #AnimeArt")

print("insta no-footer ok")
