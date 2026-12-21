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
# انتخاب مدیای هر پیج: هر سه حالت، مهاجرت قدیمی و کد قانون برنده در ack.
_photo_post = {"caption": "Rain #AnimeArt", "media_items": [{"url": "x", "type": "photo"}]}
_video_post = {"caption": "Rain #AnimeArt", "type": "Video", "productType": "clips", "media_items": [{"url": "x", "type": "video"}]}
for _mode, _post, _ready in [('photo', _photo_post, True), ('photo', _video_post, False),
                             ('video', _video_post, True), ('video', _photo_post, False),
                             ('both', _photo_post, True), ('both', _video_post, True)]:
    _out = evaluate(_post, {"media_type": _mode, "media_type_scope": "page", "skip_video": _mode == "photo"})
    assert _out["ready"] is _ready, (_mode, _out)
    assert (_out.get("rule_code") or _out.get("skip")) == f"page_media_type:{_mode}", (_mode, _out)
assert evaluate(_video_post, {"skip_video": True})["skip"] == "page_media_type:photo", 'legacy skip_video ack code'
assert evaluate(_video_post, {"media_type": "photo"})["skip"] == "media_type:photo", 'channel mode ack code distinct'
print("machine v2 ok")

# AniWall real sample: only_tags must use channel hashtag style, never raw caption
from insta_lab import caption as _cap
_cap.set_caption_cfg({"layout": ["hashtags", "footer"], "hashtag_style": {"mode": "quote", "emoji": "💠"}})
_cap.set_footer("FOOTER")
_aniwall = prepare({"caption": "raw junk caption #MushokuTensei #ErisBoreasGreyrat", "media_items": [{"type": "photo", "url": "x"}]}, {"only_tags": True, "caption_segments": {"title": "keep", "body": "keep", "keywords": "drop", "junk": "drop"}})
assert _aniwall["caption"] == "<blockquote>💠 #MushokuTensei #ErisBoreasGreyrat</blockquote>", _aniwall  # بدون فوتر
print("aniwall hashtag blockquote dry-run ok")

# Source fields + Telegram editor: same contract as mini-app live preview.
_cap.set_caption_cfg({"layout": ["hashtags", "footer"], "hashtag_style": {"mode": "quote", "emoji": "💠"}})
_cap.set_footer("FOOTER")
_live = prepare(
    {"shortcode": "ABC123", "caption": "Rain title #MushokuTensei @artist", "hashtags": ["MushokuTensei"],
     "mentions": ["artist"], "ownerUsername": "demo", "coauthorProducers": [{"username": "partner"}],
     "media_items": [{"type": "photo", "url": "x"}]},
    {"source_fields": {"text": True, "hashtags": True, "mentions": True, "page_name": True, "post_link": True, "coauthors": True},
     "caption_editor": {"title": "bold", "body": "keep", "keywords": "drop", "junk": "drop", "mentions": "underline",
                        "page_name": "strike", "post_link": "link", "coauthors": "italic"}},
)
assert "<b>Rain title</b>" in _live["caption"], _live
assert "<u>@artist</u>" in _live["caption"] and "<s>@demo</s>" in _live["caption"], _live
assert '<a href="https://www.instagram.com/p/ABC123/">پست اینستاگرام</a>' in _live["caption"], _live
assert "<i>@partner</i>" in _live["caption"], _live
assert "<blockquote>💠 #MushokuTensei</blockquote>" in _live["caption"], _live
print("source fields + telegram editor ok")
# Caption layout: order + gap + custom text — same fixture as bot preview test.
_cap.set_caption_cfg({"layout": ["hashtags", "footer"], "hashtag_style": {"mode": "quote", "emoji": "💠"}})
_cap.set_footer("FOOTER")
_layout = prepare(
    {"shortcode": "ABC123", "caption": "Rain title\nBody line", "hashtags": ["AnimeArt"],
     "mentions": ["artist"], "ownerUsername": "demo", "media_items": [{"type": "photo", "url": "x"}]},
    {"source_fields": {"text": True, "hashtags": True, "mentions": True},
     "caption_editor": {"title": "bold", "body": "keep", "keywords": "drop", "junk": "drop",
                        "mentions": "underline", "hashtags": "keep", "footer": "keep"},
     "caption_layout": {"order": ["hashtags", "title", "custom", "body", "mentions", "footer"],
                        "gap": 0, "custom_text": "✨ New post", "custom_style": "italic"},
     "hashtag_system": {"allowed": [], "map": [], "max": 0}})
assert _layout["caption"] == ("<blockquote>💠 #AnimeArt</blockquote>\n<b>Rain title</b>\n"
    "<i>✨ New post</i>\nBody line\n<u>@artist</u>"), _layout  # بدون فوتر
print("caption layout order+gap+custom ok")


# هشتگ‌ساز لایه‌ای: نمونهٔ کامل چندزبانهٔ Frieren بدون هیچ هشتگی (نمونهٔ امین)
from insta_lab.rules import build_hashtags
_frieren_caption = """クリスマス！メリークリスマス！－第3話 🎄✨
《葬送のフリーレン－フェルン＆フリーレン》
「フリーレン様、起きてください。クリスマスの旅ですよ」
『……あと五分』
千年生きても、クリスマスの朝だけは弟子に勝てない師匠でした。
さぁ、メリークリスマス～～！🎄✨

Christmas! Merry Christmas! – Episode 3 🎄✨
Frieren: Beyond Journey’s End – Fern & Frieren
”Ms. Frieren, please wake up. It‘s our Christmas trip.“
”...Five more minutes.“
Even after a thousand years, on Christmas morning the master still couldn‘t win against her apprentice.
Now, Merry Christmas～～! 🎄✨

크리스마스! 메리 크리스마스!－제3화 🎄✨
《장송의 프리렌－페른 & 프리렌》
”프리렌 님, 일어나세요. 크리스마스 여행이에요.“

聖誕！聖誕節快樂！－第3集 🎄✨
《葬送的芙莉蓮－菲倫＆芙莉蓮》
「芙莉蓮大人，請起床。是聖誕旅行喔」"""
_frieren_post = {"caption": _frieren_caption, "hashtags": [], "ownerUsername": "demo.page",
                 "media_items": [{"type": "photo", "url": "x"}]}
_built = build_hashtags(_frieren_post, {"only_tags": True})
assert _built["hashtags"] == ["#FrierenBeyondJourneysEnd", "#Fern", "#Frieren"], _built
assert all(x["source"] == "title" for x in _built["items"]), _built
assert not _built["fallbackUsed"]
_cap.set_caption_cfg({"layout": ["hashtags", "footer"], "hashtag_style": {"mode": "quote", "emoji": "💠"}})
_cap.set_footer("FOOTER")
_frieren = prepare(_frieren_post, {"only_tags": True,
    "source_fields": {"text": False, "hashtags": True, "mentions": False, "page_name": False, "post_link": False, "coauthors": False}})
assert _frieren["caption"] == "<blockquote>💠 #FrierenBeyondJourneysEnd #Fern #Frieren</blockquote>", _frieren  # بدون فوتر
assert "Christmas" not in _frieren["caption"] and "クリスマス" not in _frieren["caption"]
# لایه‌ها: کلمه کلیدی، alt/اسم پیج، عمومی با علامت، اصلاح دستی
assert build_hashtags({"caption": "art\nKeywords: dark elf, moonlight", "hashtags": []}, {})["hashtags"] == ["#DarkElf", "#Moonlight"]
assert build_hashtags({"caption": "ただの絵", "hashtags": [], "alt": "", "ownerUsername": "moon.artist"}, {})["items"][0]["source"] == "alt"
_fb = build_hashtags({"caption": "ただの絵", "hashtags": []}, {"hashtag_system": {"fallback": ["AnimeArt"]}})
assert _fb["hashtags"] == ["#AnimeArt"] and _fb["fallbackUsed"] and _fb["items"][0]["source"] == "fallback"
assert build_hashtags(_frieren_post, {"hashtag_override": ["CustomTag"]})["hashtags"] == ["#CustomTag"]
print("layered hashtag builder frieren dry-run ok")

# ── رگرسیون قرارداد بات↔ماشین ──
from insta_lab.rules import compose_caption, inclusion_decision as _inc
from insta_lab import caption as _c2
# اسم پیج خالی نباید «@» تنها بسازد
assert compose_caption({"caption": "hi"}, {"source_fields": {"text": True, "page_name": True}}) == "hi"
# override نامعتبر لایه‌ها را خفه نمی‌کند
assert build_hashtags({"caption": "x #Real", "hashtags": ["Real"]}, {"hashtag_override": ["", "#", "!!!"]})["hashtags"] == ["#Real"]
# اولویت اعشاری در کد ack بریده نمی‌شود (مثل پیش‌نمایش)
assert _inc({"caption": "go"}, {"inclusion_rules": [{"id": "a", "action": "must_go", "words": ["go"], "priority": 7.5}]})["code"] == "must_go:a@7.5"
# برند بدون فوتر گم نمی‌شود
_c2.set_caption_cfg({}); _c2.set_footer(""); _c2.set_brand_tag("MyBrand")
assert _c2.build_caption("hello #x") == "hello #x\n\n#MyBrand"
assert _c2.build_caption("hello #x", only_tags=True) == "#x\n\n#MyBrand"
_c2.set_brand_tag("")
# کپشن بلند: هشتگ blockquote و فوتر سالم، سقف ۱۰۲۴، HTML بسته
_c2.set_caption_cfg({"hashtag_style": {"mode": "quote", "emoji": "💠"}}); _c2.set_footer("FOOTER_END")
_long = prepare({"caption": "T\n" + "word " * 400 + " #Tag", "hashtags": ["Tag"],
                 "media_items": [{"url": "x", "type": "photo"}]},
                {"source_fields": {"text": True, "hashtags": True}})
assert len(_long["caption"]) <= 1024 and "FOOTER_END" not in _long["caption"], _long["caption"][-120:]
assert "<blockquote>💠 #Tag</blockquote>" in _long["caption"]
# تبلیغ: Dry و واقعی یکی؛ must_go از تبلیغ رد می‌شود
_c2.set_caption_cfg({"ad_detect": {"enabled": True, "patterns": ["giveaway"]}}); _c2.set_footer("")
_ad_post = {"caption": "big giveaway now", "media_items": [{"url": "x", "type": "photo"}]}
assert prepare(_ad_post, {})["skip"] == "ad"
assert prepare(_ad_post, {"inclusion_rules": [{"id": "go", "action": "must_go", "words": ["giveaway"], "priority": 10}]})["ready"]
_c2.set_caption_cfg({})
print("contract regressions ok")

# ادیت خود متن Caption: همان fixture بات — فونت تزئینی، ایموجی بخش، سانسور، جایگزینی؛ قانون پیج بر کانال برنده است.
_cap.set_caption_cfg({}); _cap.set_footer("")
_text = prepare(
    {"shortcode": "R1", "caption": "Redeem Code\nRewards: 100 Gems\nSecret word here",
     "media_items": [{"url": "x", "type": "photo"}]},
    {"source_fields": {"text": True, "hashtags": False},
     "caption_editor": {"title": "keep", "body": "keep", "keywords": "drop", "junk": "drop", "hashtags": "drop", "footer": "drop"},
     "caption_layout": {"order": ["title", "body"], "gap": 1},
     "caption_text_rules": [
         {"id": "c1", "find": "Redeem Code", "action": "font_bold", "emoji": "🎁"},
         {"id": "c2", "find": "Rewards", "action": "font_script", "emoji": "🏆"},
         {"id": "c3", "find": "Gems", "action": "bold"}],
     "page_caption_text_rules": [
         {"id": "p1", "find": "Secret", "action": "spoiler"},
         {"id": "p2", "find": "Gems", "action": "replace", "replace": "Primogems"}]})
assert _text["caption"] == "🎁 𝐑𝐞𝐝𝐞𝐞𝐦 𝐂𝐨𝐝𝐞\n\n🏆 ℛℯ𝓌𝒶𝓇𝒹𝓈: 100 Primogems\n<tg-spoiler>Secret</tg-spoiler> word here", _text
print("caption text editor ok")

# تنظیم هر پیج در بچ بر تنظیم کانال برنده است؛ همان fixture پیش‌نمایش بات.
_cap.set_caption_cfg({"hashtag_style": {"mode": "plain", "emoji": ""}})
_cap.set_footer("CHANNEL_FOOTER"); _cap.set_brand_tag("ChannelBrand")
_iso = prepare(
    {"shortcode": "ISO1", "caption": "Rain title #AnimeArt", "hashtags": ["AnimeArt"],
     "ownerUsername": "demo", "media_items": [{"url": "x", "type": "photo"}]},
    {"source_fields": {"text": True, "hashtags": True},
     "caption_editor": {"title": "bold", "hashtags": "keep", "footer": "keep"},
     "caption_layout": {"order": ["title", "hashtags", "footer"], "gap": 1},
     "hashtag_style": {"mode": "quote", "emoji": "✨"},
     "brand_tag": "DemoBrand", "footer_html": "DEMO_FOOTER",
     "caption_text_rules": [], "page_caption_text_rules": []})
assert _iso["caption"] == "<b>Rain title</b>\n\n<blockquote>✨ #AnimeArt #DemoBrand</blockquote>", _iso  # footer_html نادیده
_iso_empty = prepare(
    {"shortcode": "ISO2", "caption": "Rain title #AnimeArt", "hashtags": ["AnimeArt"],
     "media_items": [{"url": "x", "type": "photo"}]},
    {"source_fields": {"text": True, "hashtags": True},
     "caption_editor": {"title": "keep", "hashtags": "keep", "footer": "keep"},
     "caption_layout": {"order": ["title", "hashtags", "footer"], "gap": 1},
     "hashtag_style": {"mode": "plain", "emoji": ""},
     "brand_tag": "", "footer_html": ""})
assert "CHANNEL_FOOTER" not in _iso_empty["caption"] and "ChannelBrand" not in _iso_empty["caption"], _iso_empty
print("per-page caption isolation machine ok")

# تکه‌های واقعی Caption: همان fixture بات — شکافتن متن، هشتگ جدا، چند فیلد همزمان هر تکه.
from insta_lab.rules import split_caption_pieces as _split_pieces
_piece_post = {"shortcode": "P1", "caption": "Rain Title #AnimeArt @artist\nSecret body line\nSecond body https://example.test/x\nKeywords: dark, moon\nFollow me for more\n#ExtraTag",
               "hashtags": ["AnimeArt"], "mentions": ["artist"], "ownerUsername": "demo",
               "media_items": [{"url": "x", "type": "photo"}]}
assert [x["kind"] for x in _split_pieces(_piece_post)] == ["title", "body", "body2", "keywords", "junk", "links", "mentions", "page_name", "post_link", "hashtags"], _split_pieces(_piece_post)
_piece = prepare(_piece_post, {
    "source_fields": {"text": True, "hashtags": True, "mentions": True, "page_name": False, "post_link": False, "coauthors": False},
    "caption_editor": {"title": "keep", "body": "keep", "keywords": "keep", "junk": "keep", "mentions": "keep", "hashtags": "keep", "footer": "keep"},
    "caption_layout": {"order": ["title", "body", "keywords", "junk", "links", "mentions", "hashtags", "footer"], "gap": 1},
    "caption_pieces": {
        "title": {"keep": True, "styles": ["bold", "italic"], "font": "font_bold", "emoji": "🎁"},
        "body": {"keep": True, "styles": ["spoiler", "underline"], "find": "Secret", "replace": "Hidden"},
        "hashtags": {"keep": True, "styles": ["bold"], "emoji": "✨"}},
    "hashtag_style": {"mode": "quote", "emoji": "💠"}, "footer_html": "FOOTER", "brand_tag": ""})
assert _piece["caption"] == "<i><b>🎁 𝐑𝐚𝐢𝐧 𝐓𝐢𝐭𝐥𝐞</b></i>\n\n<tg-spoiler><u>Hidden body line</u></tg-spoiler>\n<tg-spoiler><u>Second body</u></tg-spoiler>\n\nKeywords: dark, moon\n\nFollow me for more\n\n<a href=\"https://example.test/x\">https://example.test/x</a>\n\n@artist\n\n<b>✨ <blockquote>💠 #AnimeArt #ExtraTag</blockquote></b>", _piece  # بدون فوتر
print("caption pieces multi-field machine ok")

# بدنه‌های پشت‌سرهمِ Blockquote/Expandable یک Blockquote جمع‌شونده می‌شوند؛
# قالب هر تکه می‌ماند، تکهٔ ساده رشته را قطع می‌کند، بدنهٔ تنها همان قالب
# تنظیم‌شده است و هشتگ جدا می‌ماند (همان fixture لایو بات).
from insta_lab.rules import compose_caption as _compose
_merge_post = {"shortcode": "M1", "caption": "Title\nPara one\nPara two\nPara three",
               "hashtags": ["Tag"], "ownerUsername": "demo",
               "media_items": [{"url": "x", "type": "photo"}]}
def _merge(pieces, post=_merge_post):
    return _compose(post, {
        "source_fields": {"text": True, "hashtags": True},
        "caption_layout": {"order": ["title", "body", "hashtags", "footer"], "gap": 1},
        "caption_pieces": pieces},
        footer="FOOTER", hashtags=["#Tag"],
        hashtag_style={"mode": "quote", "emoji": "💠"})
assert _merge({"body": {"keep": True, "styles": ["quote", "bold"], "emoji": "🌙"}}) == \
    "Title\n\n<blockquote expandable><b>🌙 Para one</b>\n\n<b>🌙 Para two</b>\n\n<b>🌙 Para three</b></blockquote>\n\n<blockquote>💠 #Tag</blockquote>"
assert _merge({"body": {"keep": True, "styles": ["quote", "bold"]},
               "body2": {"keep": True, "styles": ["expand", "italic"]},
               "body3": {"keep": True, "styles": ["quote"], "font": "font_bold"}}) == \
    "Title\n\n<blockquote expandable><b>Para one</b>\n\n<i>Para two</i>\n\n𝐏𝐚𝐫𝐚 𝐭𝐡𝐫𝐞𝐞</blockquote>\n\n<blockquote>💠 #Tag</blockquote>"
assert _merge({"body": {"keep": True, "styles": ["quote"]},
               "body2": {"keep": True, "styles": []},
               "body3": {"keep": True, "styles": ["quote"]}}) == \
    "Title\n\n<blockquote>Para one</blockquote>\nPara two\n<blockquote>Para three</blockquote>\n\n<blockquote>💠 #Tag</blockquote>"
assert _merge({"body": {"keep": True, "styles": ["quote"]}},
              post={**_merge_post, "caption": "Title\nOnly para"}) == \
    "Title\n\n<blockquote>Only para</blockquote>\n\n<blockquote>💠 #Tag</blockquote>"
print("body blockquote merge machine ok")

# رگرسیون اسکرین امین: تیتر Anime: و خط‌های شماره‌دار با خط خالی، هر خط
# تکهٔ بدنهٔ جدا و هشتگ #Suraimmu؛ در همهٔ مسیرهای واقعی ساخت Caption
# بدنه‌ها یک Blockquote جمع‌شونده‌اند و هشتگ جدا می‌ماند، نه Blockquote
# جدا برای هر خط.
_shot_lines = ["1) & 2) Rezero"] + [f"{i}) Anime {i}" for i in range(3, 19)] + ["19) Date a Live"]
_shot_post = {"shortcode": "SHOT", "caption": "Anime:\n\n" + "\n\n".join(_shot_lines) + "\n\n#Suraimmu",
              "hashtags": ["Suraimmu"], "media_items": [{"url": "x", "type": "photo"}]}
_shot_hs = {"mode": "quote", "emoji": "💠"}
_shot_body = "<blockquote expandable>" + "\n\n".join(
    [l.replace("&", "&amp;") for l in _shot_lines]) + "</blockquote>"
_shot_tag = "<blockquote>💠 #Suraimmu</blockquote>"
for _shot_rules in (
    {"caption_pieces": {"title": {"styles": ["bold"]}, "body": {"styles": ["quote"]}},
     "hashtag_style": _shot_hs, "brand_tag": ""},
    {"caption_pieces": {"title": {"styles": ["bold"]},
                        **{("body" if i == 1 else f"body{i}"): {"styles": ["quote"]}
                           for i in range(1, 20)}},
     "hashtag_style": _shot_hs, "brand_tag": ""},
    {"caption_editor": {"title": "bold", "body": "quote"}, "hashtag_style": _shot_hs, "brand_tag": ""},
    {"caption_editor": {"title": "bold", "body": "expand"}, "hashtag_style": _shot_hs, "brand_tag": ""},
    {"source_fields": {"text": True},
     "caption_segments": {"title": "bold", "body": "quote"}, "hashtag_style": _shot_hs, "brand_tag": ""},
):
    _shot = prepare(_shot_post, _shot_rules)["caption"]
    assert _shot == f"<b>Anime:</b>\n\n{_shot_body}\n\n{_shot_tag}", _shot
    assert _shot.count("<blockquote") == 2, _shot
# مسیر قدیمی caption_segments بدون source/editor/pieces هم همان قرارداد را دارد.
_shot_legacy = prepare(_shot_post, {"caption_segments": {"title": "bold", "body": "quote"},
                                    "hashtag_style": _shot_hs, "brand_tag": ""})["caption"]
assert _shot_legacy.count("<blockquote") == 2 and "<blockquote expandable>" in _shot_legacy, _shot_legacy
assert _shot_legacy.endswith(_shot_tag) and "#Suraimmu" not in _shot_legacy.split(_shot_tag)[0], _shot_legacy
assert "19) Date a Live</blockquote>" in _shot_legacy, _shot_legacy
# مسیر قدیمی profile/body_quote هم بدنهٔ چندخطی را یک جمع‌شونده می‌کند.
_cap.set_caption_cfg({"profile_caption": True, "body_quote": "quote",
                      "layout": ["title", "body", "hashtags"], "hashtag_style": _shot_hs, "brand_tag": ""})
_shot_profile = prepare(_shot_post, {"brand_tag": ""})["caption"]
_cap.set_caption_cfg({})
assert _shot_profile.count("<blockquote") == 2 and "<blockquote expandable>" in _shot_profile, _shot_profile
assert _shot_profile.endswith(_shot_tag), _shot_profile
print("screenshot numbered body blockquote merge machine ok")

# نمونهٔ خبر اسکرین امین: تیتر فونت تزئینی + Bold+Italic، بدنه Blockquote،
# لینک با متن دلخواه و هشتگ جدا؛ فوتر درختی بچ قدیمی نادیده گرفته می‌شود.
_news = prepare({"shortcode": "SAMPLE", "ownerUsername": "demo",
    "caption": "New Region Preview I - New Federation: Sierra Buffalo, Coming Soon!\nDiscover the environments and events of the new region!\nhttps://example.com/read-full-article\n#WutheringWaves #News",
    "hashtags": [], "mentions": [], "media_items": [{"url": "x", "type": "photo"}]}, {
    "source_fields": {"text": True, "hashtags": True, "mentions": False, "coauthors": False},
    "caption_layout": {"order": ["title", "body", "links", "hashtags", "footer"], "gap": 1},
    "caption_pieces": {
        "title": {"keep": True, "styles": ["bold", "italic"], "font": "font_script"},
        "body": {"keep": True, "styles": ["quote"]},
        "links": {"keep": True, "styles": [], "font": "font_script", "emoji": "🔗", "label": "Read Full Article"}},
    "hashtag_style": {"mode": "plain", "emoji": ""},
    "footer_html": "<b>THE GACHAVERSE</b> ›\n│\n├─ 📰 <a href=\"https://example.com/news\">Gacha News</a>\n└─ 🎨 <a href=\"https://example.com/art\">Art Archive</a>",
    "brand_tag": ""})
assert "<i><b>𝒩ℯ𝓌 ℛℯℊ𝒾ℴ𝓃" in _news["caption"], _news
assert "<blockquote>Discover the environments and events of the new region!</blockquote>" in _news["caption"], _news
assert '🔗 <a href="https://example.com/read-full-article">ℛℯ𝒶𝒹 ℱ𝓊𝓁𝓁 𝒜𝓇𝓉𝒾𝒸𝓁ℯ</a>' in _news["caption"], _news
assert "#WutheringWaves #News" in _news["caption"] and "THE GACHAVERSE" not in _news["caption"], _news
_tags_only = prepare({"shortcode": "SAMPLE", "caption": "#AnimeArt #Wallpaper", "hashtags": [],
    "media_items": [{"url": "x", "type": "photo"}]},
    {"source_fields": {"text": True, "hashtags": True}, "hashtag_style": {"mode": "plain", "emoji": ""}, "footer_html": "", "brand_tag": ""})
assert "#AnimeArt #Wallpaper" in _tags_only["caption"], _tags_only
print("news sample exact machine ok")

# فونت فانتزی کانال، حرف‌به‌حرف با نمونهٔ واقعی: تیتر حرف بزرگ ایتالیک و
# حرف کوچک ایتالیکِ درشت؛ فوتر درشت معمولی. همان fixture لایو بات.
from insta_lab.rules import unicode_font as _unicode_font
_fancy_title = "New Region Preview I - New Federation: Sierra Buffalo, Coming Soon!"
_fancy_title_out = "𝑁𝒆𝒘 𝑅𝒆𝒈𝒊𝒐𝒏 𝑃𝒓𝒆𝒗𝒊𝒆𝒘 𝐼 - 𝑁𝒆𝒘 𝐹𝒆𝒅𝒆𝒓𝒂𝒕𝒊𝒐𝒏: 𝑆𝒊𝒆𝒓𝒓𝒂 𝐵𝒖𝒇𝒇𝒂𝒍𝒐, 𝐶𝒐𝒎𝒊𝒏𝒈 𝑆𝒐𝒐𝒏!"
assert _unicode_font(_fancy_title, "font_italic") == _fancy_title_out
assert _cap.style_title(_fancy_title, "u_italic") == _fancy_title_out
assert _unicode_font("🎁 Redeem Code — Genshin Impact", "font_italic") == "🎁 𝑅𝒆𝒅𝒆𝒆𝒎 𝐶𝒐𝒅𝒆 — 𝐺𝒆𝒏𝒔𝒉𝒊𝒏 𝐼𝒎𝒑𝒂𝒄𝒕"
assert _unicode_font("THE GACHAVERSE", "font_bold") == "𝐓𝐇𝐄 𝐆𝐀𝐂𝐇𝐀𝐕𝐄𝐑𝐒𝐄"
assert _cap.style_title("THE GACHAVERSE", "u_bold") == "𝐓𝐇𝐄 𝐆𝐀𝐂𝐇𝐀𝐕𝐄𝐑𝐒𝐄"
assert _unicode_font("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz", "font_italic") == "𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍𝒂𝒃𝒄𝒅𝒆𝒇𝒈𝒉𝒊𝒋𝒌𝒍𝒎𝒏𝒐𝒑𝒒𝒓𝒔𝒕𝒖𝒗𝒘𝒙𝒚𝒛"
print("fancy font channel samples machine ok")
