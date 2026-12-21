"""موتور یکپارچهٔ بحران کپشن — هم‌ارز دقیق caption_engine.js با ۶ بُعد مستقل، واحد حذف، تشخیص تعارض + review و قوانین شرطی."""
from __future__ import annotations

import re
from typing import Any

DEFAULT_CAPTION_POLICY: dict[str, Any] = {
    "language_mode": "english_only",
    "allowed_languages": ["en"],
    "incompatible_action": "keep_english_parts",
    "fixed_caption_fallback": "",
    "delete_unit": "sentence",
    "spam_action": "drop_unit",
    "ad_action": "drop_unit",
    "mention_in_text_action": "drop_word",
    "hashtag_in_text_action": "drop_word",
    "conflict_policy": "review",
    "keep_only_first_sentence": False,
    "golden_extract_enabled": False,
    "golden_keywords": [],
    "align": "auto",
    "dedup_lines": True,
    "collapse_blank_lines": True,
    "strip_links": False,
    "max_length": 1024,
    "trim_from": "end",
    "spam_words": [],
    "ad_words": ["dm for", "promo", "sponsored", "link in bio", "discount", "code:", "تبلیغ", "سفارش", "دایرکت"],
    "keep_words": [],
    "drop_words": [],
    "replace_pairs": [],
    "conditional_rules": [],
    "translation": {
        "enabled": False,
        "target_lang": "en",
        "on_untranslated": "keep",
    },
}

_NON_LATIN_RE = re.compile(r"[\u0600-\u06ff\u0400-\u04ff\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]+")
_LATIN_RE = re.compile(r"[A-Za-z]")
_MENTION_RE = re.compile(r"(?:^|\s)@[A-Za-z0-9_.]+")
_HASHTAG_RE = re.compile(r"(?:^|\s)#[\w]+", re.UNICODE)
_LINK_RE = re.compile(r"https?://\S+|t\.me/\S+", re.IGNORECASE)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+")


def norm_caption_policy(raw: dict | None = None) -> dict[str, Any]:
    r = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_CAPTION_POLICY)
    out.update(r)
    for k in ("allowed_languages", "golden_keywords", "spam_words", "ad_words", "keep_words", "drop_words"):
        val = r.get(k)
        if isinstance(val, list):
            out[k] = [str(x or "").strip() for x in val if str(x or "").strip()]
        else:
            out[k] = list(DEFAULT_CAPTION_POLICY[k])
    out["replace_pairs"] = [p for p in (r.get("replace_pairs") or []) if isinstance(p, dict) and p.get("find")]
    out["conditional_rules"] = [c for c in (r.get("conditional_rules") or []) if isinstance(c, dict) and c.get("enabled") is not False]
    tr = r.get("translation") if isinstance(r.get("translation"), dict) else {}
    out["translation"] = {**DEFAULT_CAPTION_POLICY["translation"], **tr}
    return out


def detect_script_info(text: str) -> dict[str, Any]:
    s = str(text or "")
    latin = len(_LATIN_RE.findall(s))
    non_latin_chars = sum(len(m) for m in _NON_LATIN_RE.findall(s))
    has_english = latin > 0
    has_non_latin = non_latin_chars > 0
    return {
        "latin": latin,
        "non_latin": non_latin_chars,
        "has_english": has_english,
        "has_non_latin": has_non_latin,
        "is_only_latin": latin > 0 and not has_non_latin,
        "is_mixed": has_english and has_non_latin,
    }


def split_units(text: str, unit: str = "sentence") -> list[str]:
    s = str(text or "").replace("\r\n", "\n")
    if not s.strip():
        return []
    if unit == "paragraph":
        return [x.strip() for x in re.split(r"\n{2,}", s) if x.strip()]
    if unit == "line":
        return [x.strip() for x in s.split("\n") if x.strip()]
    if unit == "word":
        return [x.strip() for x in s.split() if x.strip()]
    out: list[str] = []
    for line in s.split("\n"):
        trimmed = line.strip()
        if not trimmed:
            continue
        for p in _SENTENCE_SPLIT_RE.split(trimmed):
            if p.strip():
                out.append(p.strip())
    return out


def _join_units(units: list[str], unit: str = "sentence") -> str:
    if not units:
        return ""
    if unit == "paragraph":
        return "\n\n".join(units)
    if unit == "line":
        return "\n".join(units)
    return " ".join(units)


def _contains_any(haystack: str, needles: list[str]) -> str | None:
    low = str(haystack or "").lower()
    for w in needles or []:
        if w and str(w).lower() in low:
            return str(w)
    return None


def _strip_non_english_tokens(text: str) -> str:
    cleaned = _NON_LATIN_RE.sub(" ", str(text or ""))
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip(" ,;:-–—\t\n")


def evaluate_caption_engine(raw_text: str, raw_policy: dict | None = None, *, must_go: bool = False) -> dict[str, Any]:
    policy = norm_caption_policy(raw_policy)
    working = str(raw_text or "")

    for pair in policy["replace_pairs"]:
        working = working.replace(str(pair["find"]), str(pair.get("replace") or ""))
    if policy.get("strip_links"):
        working = re.sub(r"\s{2,}", " ", _LINK_RE.sub("", working)).strip()

    units = split_units(working, policy["delete_unit"])
    kept: list[str] = []
    golden: list[str] = []
    extra_hashtags: list[str] = []
    removed: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    all_conflicts: list[dict[str, Any]] = []
    needs_review = False
    skip_post_reason = ""
    winner_rule = "default"

    for i, unit_text in enumerate(units):
        low = unit_text.lower()
        script = detect_script_info(unit_text)
        has_mention = bool(_MENTION_RE.search(unit_text))
        has_hashtag = bool(_HASHTAG_RE.search(unit_text))
        has_link = bool(_LINK_RE.search(unit_text))
        spam_match = _contains_any(unit_text, policy["spam_words"])
        ad_match = _contains_any(unit_text, policy["ad_words"])
        keep_match = _contains_any(unit_text, policy["keep_words"])
        drop_match = _contains_any(unit_text, policy["drop_words"])

        lang_status, lang_reason = "pass", "مجاز"
        if policy["language_mode"] in ("english_only", "latin_only"):
            if script["has_non_latin"] and not script["has_english"]:
                lang_status, lang_reason = "drop", "غیرلاتین/غیرانگلیسی"
            elif script["is_mixed"]:
                lang_status, lang_reason = "mixed", "چندزبانه (جداسازی بخش انگلیسی)"
        elif policy["language_mode"] == "non_latin_only" and script["is_only_latin"]:
            lang_status, lang_reason = "drop", "فقط لاتین"

        spam_status = "drop" if spam_match else "pass"
        ad_status = "drop" if ad_match else "pass"
        rule_status = "pass"
        rule_reason = ""
        if policy.get("keep_only_first_sentence") and i > 0:
            rule_status, rule_reason = "drop", "فقط جملهٔ اول می‌ماند"
        elif keep_match:
            rule_status, rule_reason = "keep", f"شامل کلمهٔ ماندنی: {keep_match}"
        elif drop_match:
            rule_status, rule_reason = "drop", f"شامل کلمهٔ حذفی: {drop_match}"

        conflicts = []
        if lang_status == "pass" and (spam_status == "drop" or ad_status == "drop"):
            conflicts.append({"type": "language_vs_spam_ad", "detail": "زبان مجاز است ولی هرز/تبلیغی تشخیص داده شد"})
        if (rule_status == "keep" or must_go) and (ad_status == "drop" or spam_status == "drop"):
            conflicts.append({"type": "keep_vs_ad_spam", "detail": "قانون نگه‌داشتن/must_go با فیلتر تبلیغ یا هرز تعارض دارد"})

        unit_out = unit_text
        action = "keep"
        reason = "مجاز"

        for cr in policy["conditional_rules"]:
            cond = cr.get("condition") or {}
            ctype = cond.get("type")
            val = str(cond.get("value") or "").lower()
            matched = (
                (ctype == "contains_word" and val and val in low)
                or (ctype == "contains_mention" and has_mention)
                or (ctype == "contains_hashtag" and has_hashtag)
                or (ctype == "has_link" and has_link)
                or (ctype == "is_first_sentence" and i == 0)
                or (ctype == "is_language" and ((val == "non_latin" and script["has_non_latin"]) or (val == "english" and script["has_english"])))
                or (ctype == "is_ad" and bool(ad_match))
                or (ctype == "is_spam" and bool(spam_match))
            )
            if not matched:
                continue
            cact = cr.get("action")
            cid = cr.get("id") or ""
            if cact == "send_to_review":
                needs_review = True
                action, reason = "review", f"قانون شرطی {cid}: بررسی انسانی"
                winner_rule = f"conditional:{cid or 'review'}"
            elif cact == "extract_golden":
                golden.append(unit_out)
                action, reason = "extract_golden", f"کشیدن جملهٔ مشخص ({cid or 'golden'})"
                winner_rule = f"conditional:{cid or 'golden'}"
            elif cact == "make_hashtag" and cr.get("payload"):
                extra_hashtags.append("#" + str(cr["payload"]).lstrip("#"))
            elif cact == "drop":
                action, reason = "drop", f"حذف توسط قانون شرطی ({cid})"
                winner_rule = f"conditional:{cid or 'drop'}"
            elif cact == "keep":
                action, reason = "keep", f"نگه‌داشتن توسط قانون شرطی ({cid})"
                winner_rule = f"conditional:{cid or 'keep'}"
            elif cact == "replace_text" and cr.get("payload") is not None:
                unit_out = str(cr["payload"])

        if action == "keep" and policy.get("golden_extract_enabled") and policy["golden_keywords"]:
            gk = _contains_any(unit_out, policy["golden_keywords"])
            if gk:
                golden.append(unit_out)
                action, reason = "extract_golden", f"جملهٔ مشخص‌شده با کلمهٔ «{gk}»"

        if conflicts:
            all_conflicts.append({"unit": unit_out, "conflicts": conflicts})
            if policy["conflict_policy"] == "review":
                needs_review = True
                action = "review"
                reason = "؛ ".join(c["detail"] for c in conflicts)
                winner_rule = "conflict:review"

        if action == "keep":
            if lang_status == "drop":
                inc_act = policy["incompatible_action"]
                if inc_act == "skip_post":
                    skip_post_reason = "language_incompatible"
                    action, reason = "drop", lang_reason
                elif inc_act == "review":
                    needs_review = True
                    action, reason = "review", lang_reason
                elif inc_act != "translate":
                    action, reason = "drop", lang_reason
            elif lang_status == "mixed" and policy["language_mode"] in ("english_only", "latin_only"):
                eng = _strip_non_english_tokens(unit_out)
                if eng:
                    unit_out = eng
                    reason = "جداسازی بخش انگلیسی از متن چندزبانه"
                else:
                    action, reason = "drop", "بخش انگلیسی معناداری نماند"

            if action == "keep" and spam_status == "drop":
                if policy["spam_action"] == "review":
                    needs_review = True
                    action, reason = "review", f"کلمهٔ هرز: {spam_match}"
                elif policy["spam_action"] == "drop_all":
                    skip_post_reason = "spam"
                    action, reason = "drop", f"کلمهٔ هرز: {spam_match}"
                elif policy["spam_action"] == "drop_unit" and not (policy["conflict_policy"] == "keep_wins" and rule_status == "keep"):
                    action, reason = "drop", f"کلمهٔ هرز: {spam_match}"

            if action == "keep" and ad_status == "drop":
                if must_go and policy["conflict_policy"] == "keep_wins":
                    reason = "تعارض تبلیغ و must_go به نفع ماندن حل شد"
                    winner_rule = "must_go_over_ad"
                elif policy["ad_action"] == "review":
                    needs_review = True
                    action, reason = "review", f"تبلیغی: {ad_match}"
                elif policy["ad_action"] == "skip_post":
                    skip_post_reason = "ad"
                    action, reason = "drop", f"تبلیغی: {ad_match}"
                elif policy["ad_action"] == "drop_unit":
                    action, reason = "drop", f"تبلیغی: {ad_match}"

            if action == "keep" and has_mention:
                if policy["mention_in_text_action"] == "drop_unit":
                    action, reason = "drop", "حذف واحد دارای منشن"
                elif policy["mention_in_text_action"] == "drop_word":
                    unit_out = _MENTION_RE.sub("", unit_out).strip()
                    if not unit_out:
                        action, reason = "drop", "پس از حذف منشن متنی نماند"

            if action == "keep" and has_hashtag:
                if policy["hashtag_in_text_action"] == "drop_unit":
                    action, reason = "drop", "حذف واحد دارای هشتگ"
                elif policy["hashtag_in_text_action"] == "drop_word":
                    unit_out = _HASHTAG_RE.sub("", unit_out).strip()
                    if not unit_out:
                        action, reason = "drop", "پس از حذف هشتگ متنی نماند"

            if action == "keep" and rule_status == "drop":
                action, reason = "drop", rule_reason

        trace.append({"index": i, "original": unit_text, "action": action, "reason": reason})
        if action == "keep" and unit_out.strip():
            kept.append(unit_out.strip())
        elif action == "drop":
            removed.append({"index": i, "text": unit_text, "reason": reason})

    final_text = _join_units(kept, policy["delete_unit"])
    if policy.get("dedup_lines") and final_text:
        seen: set[str] = set()
        deduped = []
        for line in final_text.split("\n"):
            k = line.strip().lower()
            if not k:
                if not policy.get("collapse_blank_lines"):
                    deduped.append(line)
                continue
            if k in seen:
                continue
            seen.add(k)
            deduped.append(line)
        final_text = "\n".join(deduped)

    if not final_text and policy["incompatible_action"] == "fixed_text" and policy.get("fixed_caption_fallback"):
        final_text = str(policy["fixed_caption_fallback"])

    if policy.get("align") == "rtl" and final_text:
        final_text = "\u200f" + final_text
    elif policy.get("align") == "ltr" and final_text:
        final_text = "\u200e" + final_text

    status = "skipped" if skip_post_reason else ("review" if needs_review else "ready")
    return {
        "text": final_text,
        "golden_sentences": golden,
        "extra_hashtags": list(dict.fromkeys(extra_hashtags)),
        "status": status,
        "skip_reason": skip_post_reason or None,
        "winner_rule": winner_rule,
        "conflicts": all_conflicts,
        "removed": removed,
        "trace": trace,
    }
