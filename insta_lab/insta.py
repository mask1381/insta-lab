"""
منطقِ هر پست اینستاگرام — منبع «اینستا» در این ماشین؛ بدون هیچ هویت کانالی.

ورودی هر پست (از batch):
    {"idx": int, "shortcode": "…", "caption": "…", "media_items": [{"url","type"}], ...}

قواعد همه از batch (per_post_rules) می‌آیند:
    {"skip_video": bool, "crop_bottom_pct": float, "only_tags": bool, ...}
هیچ قاعده‌ی کانالی (skipped hashtags خاصِ کانال و...) اینجا نیست.
"""

from __future__ import annotations

import os
import shutil
import tempfile

from insta_lab import caption as cap
from insta_lab import media
from insta_lab import rules as machine_rules


def apply_media_drops(items: list, rules: dict | None = None) -> list:
    r = rules or {}
    first = max(0, int(r.get("drop_first") or 0))
    last = max(0, int(r.get("drop_last") or 0))
    n = len(items or [])
    if n <= 1 or first + last <= 0:
        return list(items or [])
    if n - first - last < 1:
        return list(items or [])
    end = n - last if last else n
    return list(items)[first:end]


def evaluate(post: dict, rules: dict | None = None) -> dict:
    """پست را ارزیابی می‌کند → {"ready": bool, "skip": str|None, "caption": str|None, ...}"""
    r = rules or {}
    media_items = list(post.get("media_items") or [])
    if not media_items:
        return {"ready": False, "skip": "no_media"}
    has_video = any((i.get("type") or "").lower() == "video" for i in media_items)
    if has_video and bool(r.get("skip_video")):
        return {"ready": False, "skip": "video"}
    mt = machine_rules.media_type_decision(post, r)
    if mt:
        return {"ready": False, "skip": mt}
    inc = machine_rules.inclusion_decision(post, r)
    if inc and not inc["ready"]:
        return {"ready": False, "skip": inc["code"], "rule": inc["rule"]}
    if inc and inc["ready"]:
        return {"ready": True, "rule_code": inc["code"]}
    why = cap.skip_caption_reason(post.get("caption") or "", r)
    if why:
        return {"ready": False, "skip": why}
    # تبلیغ در evaluate است تا Dry Run و ارسال واقعی و پیش‌نمایش یکی باشند؛
    # must_go بالاتر برگشته و از این رد نمی‌شود.
    if cap.is_ad_text(post.get("caption") or ""):
        return {"ready": False, "skip": "ad"}
    return {"ready": True}


def prepare(post: dict, rules: dict | None = None) -> dict:
    """ارزیابی + ساخت کپشن. هنوز دانلود نمی‌کند (سریع‌ترین رد)."""
    out = evaluate(post, rules)
    if out["ready"]:
        r = dict(rules or {})
        if "brand_tag" not in r and cap.get_brand_tag():
            r["brand_tag"] = cap.get_brand_tag()
        built = machine_rules.build_hashtags(post, r)
        out["hashtags"] = built["hashtags"]
        out["hashtag_items"] = built["items"]
        out["hashtag_fallback"] = built["fallbackUsed"]
        if built["fallbackUsed"]:
            # علامت در گزارش/ack: هشتگ عمومی گذاشته شد، حدس زده نشد.
            out["rule_code"] = (out.get("rule_code") + "+hashtag_fallback") if out.get("rule_code") else "hashtag_fallback"
        tags = [t.lstrip("#") for t in built["hashtags"]]
        if isinstance(r.get("source_fields"), dict) or isinstance(r.get("caption_editor"), dict) or isinstance(r.get("caption_layout"), dict) or isinstance(r.get("caption_pieces"), dict):
            # قرارداد مینی‌اپ: منبع ساده + ادیت تلگرامی + چیدمان تکه‌ها؛
            # هشتگ و فوتر هم تکه‌اند و با ترتیب و فاصلهٔ انتخاب کاربر می‌نشینند.
            footer = str(r["footer_html"]) if "footer_html" in r else (cap.footer_text() if hasattr(cap, "footer_text") else "")
            style_cfg = {"hashtag_style": r["hashtag_style"]} if isinstance(r.get("hashtag_style"), dict) else None
            base = machine_rules.compose_caption(post, r, cap.format_hashtags(built["hashtags"], style_cfg), footer, hashtags=built["hashtags"], hashtag_style=r.get("hashtag_style"))
        else:
            seg = None if r.get("only_tags") else machine_rules.apply_caption_segments(post.get("caption") or "", r)
            if r.get("only_tags") and built["hashtags"]:
                base = cap.format_hashtags(built["hashtags"], {"hashtag_style": r["hashtag_style"]} if isinstance(r.get("hashtag_style"), dict) else None)
                footer = str(r["footer_html"]) if "footer_html" in r else (cap.footer_text() if hasattr(cap, "footer_text") else "")
                if footer and footer not in base:
                    base = (base + "\n\n" + footer).strip()
                tags = []
            else:
                base = seg if seg is not None else cap.build_caption(post.get("caption") or "", only_tags=bool(r.get("only_tags")), rules=r)
            suffix = []
            if tags:
                line = " ".join("#" + t for t in tags)
                if line not in base:
                    if "</blockquote>" in base and "#" in base.split("</blockquote>")[0]:
                        base = base.replace("</blockquote>", " " + line + "</blockquote>", 1)
                    else:
                        suffix.append(cap.format_hashtags(["#" + t for t in tags], {"hashtag_style": r["hashtag_style"]} if isinstance(r.get("hashtag_style"), dict) else None))
            footer = str(r["footer_html"]) if "footer_html" in r else (cap.footer_text() if hasattr(cap, "footer_text") else "")
            if footer and footer not in base and not (r.get("only_tags") and built["hashtags"]):
                suffix.append(footer)
            base = cap.fit_caption(base, suffix)
        out["caption"] = base
    return out


def _num(v, lo=0, hi=60, default=0):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def materialize(post: dict, rules: dict | None = None, workdir: str = "") -> list:
    """دانلود + کراپ عکس + آماده‌سازی ویدیو (صدا / برش زمانی / کراپ پایین)."""
    r = rules or {}
    media_items = apply_media_drops(list(post.get("media_items") or []), r)
    files, workdir = media.download_media_direct(media_items, workdir)
    from insta_lab.mp4 import prepare_video

    # فقط آیتم‌های دارای url با فایل‌های دانلودشده هم‌ترتیب‌اند؛ شکست‌خورده‌ها پریده‌اند
    out = []
    for path in files:
        m = __import__("re").search(r"ig_(\d+)_", os.path.basename(path))
        idx = int(m.group(1)) if m else 0
        item = media_items[idx] if idx < len(media_items) else {}
        if str(path).lower().endswith((".mp4", ".mov", ".webm", ".m4v")):
            audio = None
            aurl = (item.get("audio_url") or item.get("audioUrl") or "").strip()
            if aurl:
                adest = os.path.join(workdir, f"aud_{idx}_{os.urandom(3).hex()}.m4a")
                try:
                    session = media.build_cffi_session()
                    media._download_binary(session, aurl, adest)
                    audio = adest
                except Exception:
                    audio = None
            out.append(prepare_video(
                path,
                crop_side=r.get("crop_video_side") or "bottom",
                crop_pct=r.get("crop_video_pct") if r.get("crop_video_pct") is not None else r.get("crop_bottom_pct") or 0,
                trim_start_sec=_num(r.get("trim_start_sec")),
                trim_end_sec=_num(r.get("trim_end_sec")),
                audio_path=audio,
            ))
        else:
            out.append(media.crop_image(
                path,
                r.get("crop_photo_side") or "bottom",
                r.get("crop_photo_pct") if r.get("crop_photo_pct") is not None else r.get("crop_bottom_pct") or 0,
            ))
    return out
