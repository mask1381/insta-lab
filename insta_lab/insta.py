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
from insta_lab.caption_engine import evaluate_caption_engine, norm_caption_policy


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
    mt = machine_rules.media_type_decision(post, r)
    if mt:
        return {"ready": False, "skip": mt}
    page_mode = r.get("media_type") if r.get("media_type_scope") == "page" else ("photo" if r.get("skip_video") else None)
    page_code = f"page_media_type:{page_mode}" if page_mode in ("photo", "video", "both") else None
    inc = machine_rules.inclusion_decision(post, r)
    if inc and not inc["ready"]:
        return {"ready": False, "skip": inc["code"], "rule": inc["rule"]}
    has_policy = isinstance(r.get("caption_policy"), dict)
    policy = norm_caption_policy(r.get("caption_policy")) if has_policy else None
    raw_cap_low = (post.get("caption") or "").lower()
    ad_hit = cap.is_ad_text(post.get("caption") or "") or (
        policy is not None and any(w.lower() in raw_cap_low for w in policy.get("ad_words", []) if w)
    )
    if inc and inc["ready"]:
        if ad_hit and policy and policy.get("conflict_policy") == "review":
            return {"ready": False, "review": True, "skip": f"review:{inc['code']}+ad", "rule_code": inc["code"], "conflicts": ["must_go_vs_ad"]}
        return {"ready": True, "rule_code": inc["code"]}
    why = cap.skip_caption_reason(post.get("caption") or "", r)
    if why:
        return {"ready": False, "skip": why}
    # تبلیغ در evaluate است تا Dry Run و ارسال واقعی و پیش‌نمایش یکی باشند؛
    # must_go بالاتر بررسی شده و در حالت conflict_policy='review' به بررسی انسانی می‌رود.
    if ad_hit:
        return {"ready": False, "skip": "ad"}
    return {"ready": True, **({"rule_code": page_code} if page_code else {})}


def prepare(post: dict, rules: dict | None = None) -> dict:
    """ارزیابی + ساخت کپشن. هنوز دانلود نمی‌کند (سریع‌ترین رد)."""
    out = evaluate(post, rules)
    if out["ready"]:
        r = dict(rules or {})
        if "brand_tag" not in r and cap.get_brand_tag():
            r["brand_tag"] = cap.get_brand_tag()
        eff_post = dict(post)
        extra_tags = []
        if isinstance(r.get("caption_policy"), dict):
            eng = evaluate_caption_engine(post.get("caption") or "", r["caption_policy"], must_go=bool(out.get("rule_code", "").startswith("must_go")))
            out["caption_engine"] = eng
            if eng["status"] == "review":
                out["ready"] = False
                out["review"] = True
                out["skip"] = "caption_review"
                return out
            if eng["status"] == "skipped":
                out["ready"] = False
                out["skip"] = eng.get("skip_reason") or "caption_policy"
                return out
            eff_post["caption"] = eng["text"]
            if eng["golden_sentences"]:
                r["golden_sentences"] = eng["golden_sentences"]
            extra_tags = eng["extra_hashtags"]

        explicit_pieces = r.get("caption_pieces") if isinstance(r.get("caption_pieces"), dict) else {}
        editor_cfg = r.get("caption_editor") if isinstance(r.get("caption_editor"), dict) else {}
        hashtags_off = (
            (isinstance(explicit_pieces.get("hashtags"), dict) and explicit_pieces["hashtags"].get("keep") is False)
            or editor_cfg.get("hashtags") == "drop"
            or r.get("hashtag_mode") == "off"
        )
        if hashtags_off:
            built = {"hashtags": [], "items": [], "fallbackUsed": False}
        else:
            built = machine_rules.build_hashtags(eff_post, r)
            for et in extra_tags:
                if et not in built["hashtags"]:
                    built["hashtags"].append(et)
        out["hashtags"] = built["hashtags"]
        out["hashtag_items"] = built["items"]
        out["hashtag_fallback"] = built["fallbackUsed"]
        if built["fallbackUsed"]:
            # علامت در گزارش/ack: هشتگ عمومی گذاشته شد، حدس زده نشد.
            out["rule_code"] = (out.get("rule_code") + "+hashtag_fallback") if out.get("rule_code") else "hashtag_fallback"
        tags = [t.lstrip("#") for t in built["hashtags"]]
        use_v2 = any(isinstance(r.get(k), dict) for k in ("source_fields", "caption_editor", "caption_layout", "caption_pieces", "caption_policy"))
        if use_v2:
            # مسیر واحد مینی‌اپ/V2: منبع ساده + موتور کپشن + ادیت تلگرامی + چیدمان تکه‌ها
            out["caption_path"] = "v2"
            style_cfg = {"hashtag_style": r["hashtag_style"]} if isinstance(r.get("hashtag_style"), dict) else None
            base = machine_rules.compose_caption(eff_post, r, cap.format_hashtags(built["hashtags"], style_cfg), "", hashtags=built["hashtags"], hashtag_style=r.get("hashtag_style"))
        else:
            out["caption_path"] = "legacy_no_v2_keys"
            seg = None if r.get("only_tags") else machine_rules.apply_caption_segments(eff_post.get("caption") or "", r)
            if r.get("only_tags") and built["hashtags"]:
                base = cap.format_hashtags(built["hashtags"], {"hashtag_style": r["hashtag_style"]} if isinstance(r.get("hashtag_style"), dict) else None)
                tags = []
            else:
                base = seg if seg is not None else cap.build_caption(eff_post.get("caption") or "", only_tags=bool(r.get("only_tags")), rules=r)
            suffix = []
            if tags:
                line = " ".join("#" + t for t in tags)
                if line not in base:
                    if "</blockquote>" in base and "#" in base.split("</blockquote>")[0]:
                        base = base.replace("</blockquote>", " " + line + "</blockquote>", 1)
                    else:
                        suffix.append(cap.format_hashtags(["#" + t for t in tags], {"hashtag_style": r["hashtag_style"]} if isinstance(r.get("hashtag_style"), dict) else None))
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
