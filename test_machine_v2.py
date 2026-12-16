from insta_lab.rules import inclusion_decision, channel_hashtags, segment_caption, apply_caption_segments, media_type_decision
from insta_lab.insta import evaluate, prepare

post = {"type": "Sidecar", "productType": "carousel_container", "caption": "VOIDBORN\nDark Dimensions art\nfollow for more\nKeywords: demon girl, cosmic horror",
        "media_items": [{"url": "x", "type": "photo"}]}
rules = {"media_type": "photo",
         "inclusion_rules": [{"id": "go", "action": "must_go", "words": ["voidborn"], "priority": 5},
                             {"id": "stop", "action": "must_not_go", "words": ["dark"], "priority": 10}],
         "hashtag_system": {"allowed": ["DarkArt"], "map": [{"hashtag": "DarkArt", "words": ["demon"], "priority": 1}], "max": 5},
         "caption_segments": {"title": "bold", "body": "keep", "keywords": "drop", "junk": "drop"}}
assert media_type_decision(post, {"media_type": "video"}) == "media_type:video"
d = inclusion_decision(post, rules); assert not d["ready"] and d["code"] == "must_not_go:stop@10", d
rules["inclusion_rules"][0]["priority"] = 20
assert inclusion_decision(post, rules)["ready"]
assert channel_hashtags(post, rules) == ["DarkArt"]
seg = segment_caption(post["caption"]); assert seg["title"] and seg["junk"] and seg["keywords"], seg
out = prepare(post, rules); assert out["ready"] and "#DarkArt" in out["caption"] and "follow" not in out["caption"], out
fa = segment_caption("تیتر فارسی\nبدنهٔ واقعی اینجاست\nKeywords: anime, art, girl, dark, cosmic")
assert fa["title"] and fa["body"] and fa["keywords"], fa
rules["inclusion_rules"][1]["enabled"] = False
assert inclusion_decision(post, rules)["ready"]
rules["hashtag_system"]["map"][0]["enabled"] = False
assert channel_hashtags(post, rules) == []
print("machine v2 ok")
