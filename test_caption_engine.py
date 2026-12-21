"""تست‌های موتور کپشن، کنترل‌های رفع‌شده و quick_test در insta-lab."""
from insta_lab.caption_engine import evaluate_caption_engine
from insta_lab.insta import evaluate, prepare


def test_caption_engine_dimensions_and_conflicts():
    cap = "First English sentence. سلام دنیا! Mixed English فارسی line. Buy promo link in bio @spammer #ad"
    res = evaluate_caption_engine(cap, {
        "language_mode": "english_only",
        "delete_unit": "sentence",
        "ad_action": "drop_unit",
        "conflict_policy": "review",
        "conditional_rules": [
            {"id": "g1", "enabled": True, "condition": {"type": "is_first_sentence"}, "action": "extract_golden"},
            {"id": "t1", "enabled": True, "condition": {"type": "contains_word", "value": "Mixed"}, "action": "make_hashtag", "payload": "EnglishOnly"},
        ],
    })
    assert res["status"] == "review", res
    assert res["golden_sentences"] == ["First English sentence."], res
    assert "Mixed English" in res["text"] and "فارسی" not in res["text"], res
    assert "#EnglishOnly" in res["extra_hashtags"], res
    assert len(res["removed"]) >= 1


def test_inclusion_on_metadata_and_must_go_conflict():
    from insta_lab import caption as cap
    cap.set_caption_cfg({"ad_detect": {"enabled": True}})
    post = {
        "shortcode": "M_ALT",
        "caption": "DM for promo!",
        "alt": "Genshin Impact Raiden",
        "hashtags": ["Genshin"],
        "media_items": [{"type": "photo", "url": "https://example.com/a.jpg"}],
    }
    res = evaluate(post, {
        "inclusion_rules": [{"id": "r1", "enabled": True, "action": "must_go", "priority": 5, "match": "any", "words": ["raiden"]}],
        "caption_policy": {"conflict_policy": "review"},
    })
    assert res.get("review") is True and res["ready"] is False, res


def test_hashtags_completely_off():
    post = {
        "shortcode": "NO_TAG",
        "caption": "Clean English caption #KeepMeOut",
        "hashtags": ["KeepMeOut"],
        "media_items": [{"type": "photo", "url": "https://example.com/b.jpg"}],
    }
    res = prepare(post, {
        "brand_tag": "AniWall",
        "caption_pieces": {"hashtags": {"keep": False}},
    })
    assert res["ready"] is True
    assert res["hashtags"] == []
    assert "#" not in res["caption"], res["caption"]
