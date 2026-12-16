"""قانون‌های ماشین اینستا: نوع پست، شامل شدن با اولویت، Hashtag کانال، تکه‌های Caption.
هیچ قانون محتوایی هاردکد نیست؛ همه از batch/channel_rules می‌آید."""
from __future__ import annotations
import html, re, unicodedata

def _norm(s): return unicodedata.normalize('NFKC', str(s or '')).casefold()
def _contains(text, word):
    t, w = _norm(text), _norm(word).strip()
    return bool(w) and w in t

def post_media_kind(post):
    t = _norm(post.get('type')); p = _norm(post.get('productType') or post.get('product_type'))
    items = post.get('media_items') or []
    if t == 'video' or p in ('clips', 'igtv') or any((i.get('type') or '').lower() == 'video' for i in items):
        return 'video'
    if t in ('image', 'sidecar') or p in ('feed', 'carousel_container') or items:
        return 'photo'
    return 'unknown'

def media_type_decision(post, rules):
    want = (rules or {}).get('media_type') or 'both'
    if want not in ('video', 'photo'):
        return None
    return None if post_media_kind(post) == want else f'media_type:{want}'

def inclusion_decision(post, rules):
    """برنده = بالاترین اولویت؛ تساوی اولویت: must_not_go (ایمن‌تر)."""
    caption = post.get('caption') or ''
    hits = []
    for r in (rules or {}).get('inclusion_rules') or []:
        if r.get('enabled') is False: continue
        words = [w for w in (r.get('words') or []) if str(w).strip()]
        if not words: continue
        ok = all(_contains(caption, w) for w in words) if r.get('match') == 'all' else any(_contains(caption, w) for w in words)
        if ok:
            hits.append((float(r.get('priority') or 0), 1 if r.get('action') != 'must_go' else 0, r))
    if not hits: return None
    hits.sort(key=lambda x: (x[0], x[1]), reverse=True)
    prio, _, r = hits[0]
    rid = re.sub(r'[^A-Za-z0-9_-]', '_', str(r.get('id') or 'rule'))[:40]
    code = f"{r.get('action') or 'must_not_go'}:{rid}@{prio:g}"
    return {'ready': r.get('action') == 'must_go', 'code': code, 'rule': r}

def channel_hashtags(post, rules):
    system = (rules or {}).get('hashtag_system') or {}
    allowed = {str(t).lstrip('#').casefold(): str(t).lstrip('#') for t in system.get('allowed') or []}
    text = ' '.join([post.get('caption') or '', post.get('alt') or ''] + list(post.get('hashtags') or []))
    found = []
    for m in sorted(system.get('map') or [], key=lambda x: -float(x.get('priority') or 0)):
        if m.get('enabled') is False: continue
        tag = str(m.get('hashtag') or '').lstrip('#')
        if not tag or (allowed and tag.casefold() not in allowed): continue
        if any(_contains(text, w) for w in m.get('words') or []):
            tag = allowed.get(tag.casefold(), tag)
            if tag not in found: found.append(tag)
    maxn = int(system.get('max') or 0)
    return found[:maxn] if maxn else found

_JUNK = re.compile(r'(follow|like|share|comment|tag a friend|link in bio|dm for|credit|repost|save this|turn on notification)', re.I)
def segment_caption(caption):
    """تیتر/بدنه/کلمه کلیدی/هرز — خط‌به‌خط، برای لاتین و غیرلاتین."""
    lines = [l.strip() for l in str(caption or '').splitlines()]
    segs = {'title': [], 'body': [], 'keywords': [], 'junk': []}
    first = True
    for line in lines:
        if not line: continue
        low = line.casefold()
        if _JUNK.search(line):
            segs['junk'].append(line)
        elif low.startswith(('keywords:', 'keyword:', 'tags:')) or (line.count(',') >= 4 and len(line) > 40 and not re.search(r'[.!؟?]$', line)):
            segs['keywords'].append(line)
        elif first:
            segs['title'].append(line); first = False
        else:
            segs['body'].append(line)
    return segs

def _fmt(text, action):
    t = html.escape(text)
    return {'bold': f'<b>{t}</b>', 'italic': f'<i>{t}</i>', 'underline': f'<u>{t}</u>',
            'strike': f'<s>{t}</s>', 'quote': f'<blockquote>{t}</blockquote>',
            'expand': f'<blockquote expandable>{t}</blockquote>', 'code': f'<code>{t}</code>',
            'spoiler': f'<tg-spoiler>{t}</tg-spoiler>'}.get(action, t)

def apply_caption_segments(caption, rules):
    cfg = (rules or {}).get('caption_segments')
    if not isinstance(cfg, dict): return None
    segs = segment_caption(caption); out = []
    for name in ('title', 'body', 'keywords', 'junk'):
        action = cfg.get(name, 'keep')
        if action == 'drop' or not segs[name]: continue
        out.append(_fmt('\n'.join(segs[name]), action))
    return '\n\n'.join(out)

def _post_url(post):
    code = (post or {}).get('shortcode') or ''
    return f'https://www.instagram.com/p/{code}/' if code else ''

def _fmt_post(text, action, post):
    t = html.escape(str(text or '').strip())
    if not t or action == 'drop':
        return ''
    if action == 'link':
        url = _post_url(post)
        return f'<a href="{html.escape(url)}">{t}</a>' if url else t
    return {
        'bold': f'<b>{t}</b>', 'italic': f'<i>{t}</i>', 'underline': f'<u>{t}</u>',
        'strike': f'<s>{t}</s>', 'quote': f'<blockquote>{t}</blockquote>',
        'expand': f'<blockquote expandable>{t}</blockquote>', 'code': f'<code>{t}</code>',
        'spoiler': f'<tg-spoiler>{t}</tg-spoiler>',
    }.get(action, t)

def compose_caption(post, rules, hashtag_html=''):
    """«چه چیزی از اینستا بیاید» + ادیت تلگرامی هر تکه؛ همان قرارداد پیش‌نمایش مینی‌اپ."""
    r = rules or {}
    source = r.get('source_fields') if isinstance(r.get('source_fields'), dict) else {}
    editor = r.get('caption_editor') if isinstance(r.get('caption_editor'), dict) else {}
    legacy = r.get('caption_segments') if isinstance(r.get('caption_segments'), dict) else {}
    ed = {'title': 'keep', 'body': 'keep', 'keywords': 'drop', 'junk': 'drop',
          'mentions': 'keep', 'page_name': 'keep', 'post_link': 'link', 'coauthors': 'keep',
          **legacy, **editor}
    caption = post.get('caption') or ''
    out = []
    if source.get('text', True) and not r.get('only_tags'):
        segs = segment_caption(caption)
        for name in ('title', 'body', 'keywords', 'junk'):
            text = '\n'.join(segs[name])
            if not source.get('hashtags', True):
                text = re.sub(r'#[^\s#]+', '', text).strip()
            piece = _fmt_post(text, ed.get(name, 'keep'), post)
            if piece:
                out.append(piece)
    if source.get('mentions'):
        mentions = []
        for m in list(post.get('mentions') or []) + [x[1:] for x in re.findall(r'@[A-Za-z0-9._]+', caption)]:
            x = '@' + str(m).lstrip('@')
            if x not in mentions:
                mentions.append(x)
        piece = _fmt_post(' '.join(mentions), ed.get('mentions', 'keep'), post)
        if piece:
            out.append(piece)
    if source.get('coauthors'):
        names = ['@' + str(u.get('username')) for u in (post.get('coauthorProducers') or []) if isinstance(u, dict) and u.get('username')]
        piece = _fmt_post(' '.join(names), ed.get('coauthors', 'keep'), post)
        if piece:
            out.append(piece)
    if source.get('page_name'):
        owner = str(post.get('ownerUsername') or post.get('owner') or '').strip().lstrip('@')
        piece = _fmt_post('@' + owner, ed.get('page_name', 'keep'), post) if owner else ''
        if piece:
            out.append(piece)
    if source.get('post_link'):
        piece = _fmt_post('پست اینستاگرام', ed.get('post_link', 'link'), post)
        if piece:
            out.append(piece)
    if hashtag_html:
        out.append(hashtag_html)
    return '\n\n'.join(out)

# ── هشتگ‌ساز لایه‌ای (همان قرارداد پیش‌نمایش مینی‌اپ) ──
HASHTAG_SOURCE_LABELS = {
    'manual': 'اصلاح دستی تو', 'post': 'هشتگ خود پست',
    'keywords': 'کلمه‌های کلیدی Caption', 'title': 'تیتر و اسم اثر و کاراکتر',
    'alt': 'متن جایگزین عکس و اسم پیج', 'dictionary': 'دیکشنری و نگاشت کانال',
    'fallback': 'هشتگ عمومی کانال (هیچ لایه‌ای جواب نداد)',
}

def clean_hashtag(t):
    x = re.sub(r'[^\w]', '', str(t or '').lstrip('#').strip(), flags=re.UNICODE)
    return f'#{x}' if x else ''

def phrase_to_hashtag(phrase):
    words = re.findall(r'[\w]+', str(phrase or '').replace("'", '').replace('’', ''), flags=re.UNICODE)
    if not words: return ''
    return clean_hashtag(''.join(w[:1].upper() + w[1:] for w in words))

def _map_hits(text, system):
    allowed = {str(t).lstrip('#').casefold(): str(t).lstrip('#') for t in system.get('allowed') or []}
    out = []
    for m in sorted(system.get('map') or [], key=lambda x: -float(x.get('priority') or 0)):
        if m.get('enabled') is False: continue
        tag = str(m.get('hashtag') or '').lstrip('#')
        if not tag or (allowed and tag.casefold() not in allowed): continue
        hit = next((w for w in m.get('words') or [] if _contains(text, w)), None)
        if hit:
            out.append({'tag': '#' + allowed.get(tag.casefold(), tag), 'matched': hit})
    return out

def parse_title_hashtags(caption):
    lines = [l.strip() for l in str(caption or '').splitlines() if l.strip()][:8]
    for line in lines:
        m = re.match(r'^(.{2,80}?)\s+[–—-]\s+(.{2,80})$', line)
        if not m: continue
        work, rest = m.group(1), m.group(2)
        if not re.search(r'[A-Za-z]', work) or not re.search(r'[A-Za-z]', rest): continue
        if re.search(r'[.!?。！？]$', line): continue
        if re.search(r'\b(episode|chapter|part|vol)\b', rest, re.I) or '!' in work: continue
        tags = []
        wt = phrase_to_hashtag(work.replace('《', '').replace('》', ''))
        if wt: tags.append({'tag': wt, 'matched': work.strip()})
        for name in re.split(r'\s*(?:&|,|、|・|\band\b)\s*', rest, flags=re.I):
            t = phrase_to_hashtag(name.replace('《', '').replace('》', ''))
            if t and t.casefold() not in {x['tag'].casefold() for x in tags}:
                tags.append({'tag': t, 'matched': name.strip()})
        if len(tags) >= 2: return tags
    return []

def build_hashtags(post, rules):
    """لایه‌ها: اصلاح دستی ← هشتگ پست ← کلمه کلیدی ← تیتر/دیکشنری ← alt/اسم پیج ← عمومی.
    → {'items':[{tag,source,sourceLabel,matched}], 'hashtags':[tag], 'fallbackUsed':bool}"""
    r = rules or {}
    system = r.get('hashtag_system') or {}
    items, seen = [], set()
    def add(tag, source, matched=''):
        t = clean_hashtag(tag)
        if t and t.casefold() not in seen:
            seen.add(t.casefold())
            items.append({'tag': t, 'source': source,
                          'sourceLabel': HASHTAG_SOURCE_LABELS.get(source, source), 'matched': matched})
    def add_all(lst, source):
        for x in lst: add(x.get('tag') if isinstance(x, dict) else x, source, x.get('matched', '') if isinstance(x, dict) else '')
    def finish(fallback_used):
        maxn = int(system.get('max') or 0)
        capped = items[:maxn] if maxn else items
        return {'items': capped, 'hashtags': [x['tag'] for x in capped], 'fallbackUsed': fallback_used}

    override = r.get('hashtag_override') or []
    if override:
        add_all([{'tag': t} for t in override], 'manual')
        # overrideای که هیچ هشتگ معتبری ندارد نباید همهٔ لایه‌ها را خفه کند.
        if items:
            return finish(False)

    source = r.get('source_fields') if isinstance(r.get('source_fields'), dict) else {}
    caption = post.get('caption') or ''
    if source.get('hashtags', True) or r.get('only_tags'):
        for t in post.get('hashtags') or []: add(t, 'post')
        for t in re.findall(r'#[^\s#]+', caption): add(t, 'post')

    segs = segment_caption(caption)
    if not items and segs['keywords']:
        kw = '\n'.join(segs['keywords'])
        hits = _map_hits(kw, system)
        if hits: add_all(hits, 'keywords')
        else:
            body = re.sub(r'^\s*(keywords?|tags?)\s*:', '', kw, flags=re.I)
            for s in re.split(r'[,\n]', body):
                s = s.strip()
                if s and re.search(r'[A-Za-z]', s) and len(s.split()) <= 4:
                    add(phrase_to_hashtag(s), 'keywords', s)
    if not items:
        title_text = '\n'.join([*segs['title'], *caption.splitlines()[:8]])
        hits = _map_hits(title_text, system)
        if hits: add_all(hits, 'title')
        else: add_all(parse_title_hashtags(caption), 'title')
    if not items:
        alt_text = f"{post.get('alt') or ''} {post.get('ownerUsername') or ''}"
        hits = _map_hits(alt_text, system)
        if hits: add_all(hits, 'alt')
        else:
            add_all(parse_title_hashtags(post.get('alt') or ''), 'alt')
            if not items and post.get('ownerUsername'):
                add(phrase_to_hashtag(post['ownerUsername']), 'alt', post['ownerUsername'])

    dict_text = ' '.join([caption, post.get('alt') or ''] + list(post.get('hashtags') or []))
    add_all(_map_hits(dict_text, system), 'dictionary')

    fallback_used = False
    if not items:
        general = system.get('fallback') or ([r['brand_tag']] if r.get('brand_tag') else [])
        if general:
            add_all([{'tag': t} for t in general], 'fallback')
            fallback_used = True
    elif r.get('brand_tag'):
        add(r['brand_tag'], 'dictionary', 'برند کانال')
    return finish(fallback_used)
