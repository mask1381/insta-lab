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
    code = f"{r.get('action') or 'must_not_go'}:{rid}@{int(prio)}"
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
        piece = _fmt_post('@' + str(post.get('ownerUsername') or post.get('owner') or ''), ed.get('page_name', 'keep'), post)
        if piece:
            out.append(piece)
    if source.get('post_link'):
        piece = _fmt_post('پست اینستاگرام', ed.get('post_link', 'link'), post)
        if piece:
            out.append(piece)
    if hashtag_html:
        out.append(hashtag_html)
    return '\n\n'.join(out)
