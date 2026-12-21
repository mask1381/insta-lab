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
    r = rules or {}
    want = r.get('media_type') or ('photo' if r.get('skip_video') else 'both')
    if want not in ('video', 'photo'):
        return None
    if post_media_kind(post) == want:
        return None
    # انتخاب خود پیج در ack از انتخاب کانال جدا و روشن است.
    return f'page_media_type:{want}' if r.get('media_type_scope') == 'page' or r.get('skip_video') else f'media_type:{want}'

def inclusion_decision(post, rules):
    """برنده = بالاترین اولویت؛ تساوی اولویت: must_not_go (ایمن‌تر). روی کپشن، هشتگ، آلت، صاحب پیج و منشن کار می‌کند."""
    caption = post.get('caption') or ''
    tags_txt = ' '.join('#' + str(h).lstrip('#') for h in (post.get('hashtags') or []))
    alt_txt = post.get('alt') or ''
    owner_txt = post.get('ownerUsername') or ''
    mentions_txt = ' '.join('@' + str(m).lstrip('@') for m in (post.get('mentions') or []))
    all_hay = '\n'.join(x for x in (caption, tags_txt, alt_txt, owner_txt, mentions_txt) if x)
    hits = []
    for r in (rules or {}).get('inclusion_rules') or []:
        if r.get('enabled') is False: continue
        words = [w for w in (r.get('words') or []) if str(w).strip()]
        if not words: continue
        fields = r.get('fields')
        if isinstance(fields, list) and fields:
            parts = []
            for f in fields:
                if f == 'caption': parts.append(caption)
                elif f == 'hashtags': parts.append(tags_txt)
                elif f == 'alt': parts.append(alt_txt)
                elif f == 'owner': parts.append(owner_txt)
                elif f == 'mentions': parts.append(mentions_txt)
            target = '\n'.join(parts)
        else:
            target = all_hay
        ok = all(_contains(target, w) for w in words) if r.get('match') == 'all' else any(_contains(target, w) for w in words)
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
        # هشتگ تکهٔ جداست و نباید داخل بدنه/تیتر بماند؛ prepare آن را جدا
        # با ظاهر هشتگ کانال اضافه می‌کند (همان قرارداد compose_caption).
        lines = [re.sub(r'[ \t]{2,}', ' ', re.sub(r'#[^\s#]+', '', l)).strip()
                 for l in segs[name]]
        lines = [l for l in lines if l]
        if not lines: continue
        # بدنهٔ چندخطیِ Blockquote یک Blockquote جمع‌شونده می‌شود، نه
        # Blockquote جدا برای هر خط؛ بدنهٔ تک‌خطی همان قالب تنظیم‌شده است.
        if name == 'body' and action == 'quote' and len(lines) > 1:
            action = 'expand'
        out.append(_fmt('\n'.join(lines), action))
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

# فونت‌های تزئینی یونیکد — قالب متن، نه محتوا.
# font_italic دقیقاً سبک کانال است: حرف بزرگ ایتالیک (U+1D434+) و حرف کوچک
# ایتالیکِ درشت (U+1D482+)؛ font_bold درشت معمولی (U+1D400+/U+1D41A+) است.
_FONT_MAPS = {
    'font_bold': (0x1D400, 0x1D41A, 0x1D7CE, {}),
    'font_italic': (0x1D434, 0x1D482, None, {}),
    'font_script': (0x1D49C, 0x1D4B6, None, {'B': 0x212C, 'E': 0x2130, 'F': 0x2131, 'H': 0x210B, 'I': 0x2110, 'L': 0x2112, 'M': 0x2133, 'R': 0x211B, 'e': 0x212F, 'g': 0x210A, 'o': 0x2134}),
    'font_fraktur': (0x1D504, 0x1D51E, None, {'C': 0x212D, 'H': 0x210C, 'I': 0x2111, 'R': 0x211C, 'Z': 0x2128}),
    'font_sans': (0x1D5D4, 0x1D5EE, 0x1D7EC, {}),
    'font_mono': (0x1D670, 0x1D68A, 0x1D7F6, {}),
    'font_double': (0x1D538, 0x1D552, 0x1D7D8, {'C': 0x2102, 'H': 0x210D, 'N': 0x2115, 'P': 0x2119, 'Q': 0x211A, 'R': 0x211D, 'Z': 0x2124}),
}
def unicode_font(text, action):
    m = _FONT_MAPS.get(action)
    if not m:
        return str(text or '')
    out = []
    for ch in str(text or ''):
        if ch in m[3]:
            out.append(chr(m[3][ch]))
        elif 'A' <= ch <= 'Z':
            out.append(chr(m[0] + ord(ch) - 65))
        elif 'a' <= ch <= 'z':
            out.append(chr(m[1] + ord(ch) - 97))
        elif m[2] and '0' <= ch <= '9':
            out.append(chr(m[2] + ord(ch) - 48))
        else:
            out.append(ch)
    return ''.join(out)

_TEXT_TAGS = {'bold': 'b', 'italic': 'i', 'underline': 'u', 'strike': 's', 'code': 'code',
              'spoiler': 'tg-spoiler', 'quote': 'blockquote', 'expand': 'blockquote expandable'}
_TEXT_ACTIONS = set(_TEXT_TAGS) | set(_FONT_MAPS) | {'link', 'delete', 'replace'}
def norm_caption_text_rules(raw):
    out = []
    for r in (raw or [])[:100] if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        find = str(r.get('find') or '').strip()[:200]
        if not find:
            continue
        href = str(r.get('href') or '')[:500]
        out.append({'id': str(r.get('id') or ''), 'find': find,
                    'action': r.get('action') if r.get('action') in _TEXT_ACTIONS else 'bold',
                    'replace': str(r.get('replace') or '')[:500],
                    'href': href if re.match(r'https?://', href, re.I) else '',
                    'emoji': str(r.get('emoji') or '')[:16],
                    'enabled': r.get('enabled') is not False})
    return out

def apply_caption_text_rules(text, channel_rules, page_rules, post):
    """قانون ادیت متن روی متن خام؛ قانون پیج بر قانون کانال با همان کلمه برنده است."""
    merged = {}
    for r in norm_caption_text_rules(channel_rules) + norm_caption_text_rules(page_rules):
        if r['enabled']:
            merged[r['find'].casefold()] = r
    rules = sorted(merged.values(), key=lambda r: -len(r['find']))
    parts = [(str(text or ''), False)]
    for r in rules:
        nxt = []
        for t, is_html in parts:
            if is_html:
                nxt.append((t, True)); continue
            low, needle, i = t.casefold(), r['find'].casefold(), 0
            while True:
                j = low.find(needle, i)
                if j < 0:
                    nxt.append((t[i:], False)); break
                if j > i:
                    nxt.append((t[i:j], False))
                hit = t[j:j + len(r['find'])]
                if r['action'] == 'delete':
                    out = ''
                elif r['action'] == 'replace':
                    out = html.escape(r['replace'])
                elif r['action'] == 'link':
                    out = f'<a href="{html.escape(r["href"] or _post_url(post))}">{html.escape(hit)}</a>'
                elif r['action'] in _FONT_MAPS:
                    out = html.escape(unicode_font(hit, r['action']))
                elif r['action'] in _TEXT_TAGS:
                    tag = _TEXT_TAGS[r['action']]
                    out = f'<{tag}>{html.escape(hit)}</{tag.split(" ")[0]}>'
                else:
                    out = html.escape(hit)
                if r['emoji'] and out:
                    out = f'{html.escape(r["emoji"])} {out}'
                nxt.append((out, True))
                i = j + len(r['find'])
        parts = nxt
    return ''.join(t if is_html else html.escape(t) for t, is_html in parts)

def _fmt_html(html_text, action, post):
    t = str(html_text or '').strip()
    if not t or action == 'drop':
        return ''
    if action == 'link':
        url = _post_url(post)
        return f'<a href="{html.escape(url)}">{t}</a>' if url else t
    return {'bold': f'<b>{t}</b>', 'italic': f'<i>{t}</i>', 'underline': f'<u>{t}</u>',
            'strike': f'<s>{t}</s>', 'quote': f'<blockquote>{t}</blockquote>',
            'expand': f'<blockquote expandable>{t}</blockquote>', 'code': f'<code>{t}</code>',
            'spoiler': f'<tg-spoiler>{t}</tg-spoiler>'}.get(action, t)


CAPTION_PIECES = ['title', 'body', 'custom', 'keywords', 'junk', 'links', 'mentions',
                  'coauthors', 'page_name', 'post_link', 'hashtags', 'footer']
_CAPTION_STYLES = {'keep', 'drop', 'bold', 'italic', 'underline', 'strike',
                   'quote', 'expand', 'code', 'spoiler', 'link'}

def norm_caption_layout(raw):
    r = raw if isinstance(raw, dict) else {}
    order = []
    for k in r.get('order') or []:
        if k in CAPTION_PIECES and k not in order:
            order.append(k)
    order += [k for k in CAPTION_PIECES if k not in order]
    gap = r.get('gap')
    return {
        'order': order,
        'gap': gap if gap in (0, 1, 2) else 1,
        'custom_text': str(r.get('custom_text') or '')[:500],
        'custom_style': r.get('custom_style') if r.get('custom_style') in _CAPTION_STYLES else 'keep',
    }

def _clip_html(s, limit):
    s = str(s or '')
    if len(s) <= limit:
        return s
    s = s[:max(0, limit - 96)]
    if s.rfind('<') > s.rfind('>'):
        s = s[:s.rfind('<')]
    if s.rfind('&') > s.rfind(';'):
        s = s[:s.rfind('&')]
    # بستن تگ‌های باز، مثل clipHtml بات
    stack = []
    for m in re.finditer(r'</?([a-z][a-z0-9-]*)\b[^>]*>', s, re.I):
        name = m.group(1).lower()
        if name in ('br', 'hr', 'img'):
            continue
        if m.group(0).startswith('</'):
            if name in stack:
                while stack and stack[-1] != name:
                    stack.pop()
                if stack:
                    stack.pop()
        else:
            stack.append(name)
    return s + ''.join(f'</{t}>' for t in reversed(stack))


# ── تکه‌های واقعی Caption (همان قرارداد پیش‌نمایش مینی‌اپ) ──
# متن خام شکافته می‌شود؛ هر تکه چند فیلد همزمان دارد و هشتگ تکهٔ جداست.
PIECE_LABELS = {'title': 'تیتر', 'body': 'بدنه', 'custom': 'متن ثابت من', 'keywords': 'کلمه‌های کلیدی',
                'junk': 'تکهٔ هرز', 'links': 'لینک‌ها', 'mentions': 'منشن‌ها', 'coauthors': 'همکارهای Collab',
                'page_name': 'اسم پیج', 'post_link': 'لینک پست', 'hashtags': 'هشتگ‌ها', 'footer': 'فوتر'}
_PIECE_STYLES = {'bold', 'italic', 'underline', 'strike', 'spoiler', 'code', 'quote', 'expand'}
_PIECE_KIND_RE = re.compile(r'^(title|body\d*|custom|keywords\d*|junk\d*|links|mentions|coauthors|page_name|post_link|hashtags|footer)$')

def piece_base(kind):
    return re.sub(r'\d+$', '', str(kind or ''))

def norm_caption_pieces(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    for kind, v in list(raw.items())[:60]:
        if not _PIECE_KIND_RE.match(str(kind)) or not isinstance(v, dict):
            continue
        if piece_base(kind) == 'footer':
            continue  # فوتر فقط دست AIDA Assistant است؛ ماشین هیچ فوتر نمی‌سازد و footer_html بچ قدیمی نادیده گرفته می‌شود.
        href = str(v.get('href') or '')[:500]
        out[kind] = {
            'keep': v.get('keep') is not False,
            'styles': [x for x in dict.fromkeys(v.get('styles') or []) if x in _PIECE_STYLES],
            'font': v.get('font') if v.get('font') in _FONT_MAPS else '',
            'emoji': str(v.get('emoji') or '').strip()[:16],
            'link': bool(v.get('link')),
            'href': href if re.match(r'https?://', href, re.I) else '',
            'label': str(v.get('label') or '')[:200],
            'find': str(v.get('find') or '')[:200],
            'replace': str(v.get('replace') or '')[:500],
        }
    return out

def split_caption_pieces(post, page=None):
    caption = str((post or {}).get('caption') or '')
    tags, seen = [], set()
    for t in list((post or {}).get('hashtags') or []) + re.findall(r'#[^\s#]+', caption):
        x = clean_hashtag(t)
        if x and x.casefold() not in seen:
            seen.add(x.casefold()); tags.append(x)
    mentions, seen_m = [], set()
    for m in list((post or {}).get('mentions') or []) + [x[1:] for x in re.findall(r'@[A-Za-z0-9._]+', caption)]:
        x = '@' + str(m).lstrip('@')
        if len(x) > 1 and x.casefold() not in seen_m:
            seen_m.add(x.casefold()); mentions.append(x)
    links = list(dict.fromkeys(re.findall(r'https?://[^\s)]+', caption)))
    pieces, counts = [], {}
    def push(base, text):
        if not str(text or '').strip():
            return
        counts[base] = counts.get(base, 0) + 1
        kind = f"{base}{counts[base]}" if counts[base] > 1 else base
        pieces.append({'kind': kind, 'base': base,
                       'label': PIECE_LABELS[base] + (f" {counts[base]}" if counts[base] > 1 else ''),
                       'text': str(text).strip()})
    first = True
    for raw in caption.splitlines():
        line = re.sub(r'https?://[^\s)]+', '', raw)
        line = re.sub(r'#[^\s#]+', '', line)
        line = re.sub(r'@[A-Za-z0-9._]+', '', line)
        line = re.sub(r'[ \t]{2,}', ' ', line).strip()
        if not line:
            continue
        low = line.casefold()
        if _JUNK.search(line):
            push('junk', line)
        elif low.startswith(('keywords:', 'keyword:', 'tags:')) or (line.count(',') >= 4 and len(line) > 40 and not re.search(r'[.!؟?]$', line)):
            push('keywords', line)
        elif first:
            push('title', line); first = False
        else:
            push('body', line)
    if links:
        push('links', '\n'.join(links))
    if mentions:
        push('mentions', ' '.join(mentions))
    coauthors = ['@' + str(u.get('username')) for u in ((post or {}).get('coauthorProducers') or []) if isinstance(u, dict) and u.get('username')]
    if coauthors:
        push('coauthors', ' '.join(coauthors))
    owner = str((post or {}).get('ownerUsername') or (page or {}).get('username') or '').strip().lstrip('@')
    if owner:
        push('page_name', '@' + owner)
    if (post or {}).get('shortcode'):
        push('post_link', 'پست اینستاگرام')
    if tags:
        push('hashtags', ' '.join(tags))
    return pieces

_PIECE_WRAP = [('bold', 'b'), ('italic', 'i'), ('underline', 'u'), ('strike', 's'),
               ('code', 'code'), ('spoiler', 'tg-spoiler'), ('quote', 'blockquote'), ('expand', 'blockquote expandable')]

def apply_piece_fields(html_text, rule, post):
    out = str(html_text or '')
    if not out:
        return ''
    for style, tag in _PIECE_WRAP:
        if style in (rule.get('styles') or []):
            out = f"<{tag}>{out}</{tag.split(' ')[0]}>"
    if rule.get('link'):
        url = rule.get('href') or _post_url(post)
        if url:
            out = f'<a href="{html.escape(url)}">{out}</a>'
    return out

def _transform_piece_text(text, rule):
    t = str(text or '')
    if rule.get('find'):
        needle, out, i = rule['find'].casefold(), '', 0
        while True:
            j = t.casefold().find(needle, i)
            if j < 0:
                out += t[i:]; break
            out += t[i:j] + (rule.get('replace') or '')
            i = j + len(rule['find'])
        t = out
    if rule.get('font'):
        t = unicode_font(t, rule['font'])
    return t

def _format_hashtag_piece(text, style):
    joined = str(text or '').strip()
    if not joined:
        return ''
    st = style if isinstance(style, dict) else {}
    mode = st.get('mode') if st.get('mode') in ('plain', 'quote', 'expand') else 'plain'
    emoji = str(st.get('emoji') or '').strip()[:16]
    inner = f"{html.escape(emoji)} {joined}" if emoji else joined
    if mode == 'quote':
        return f'<blockquote>{inner}</blockquote>'
    if mode == 'expand':
        return f'<blockquote expandable>{inner}</blockquote>'
    return inner

def compose_caption(post, rules, hashtag_html='', footer='', hashtags=None, hashtag_style=None):
    """تکه‌های واقعی Caption + چند فیلد همزمان هر تکه؛ همان قرارداد پیش‌نمایش مینی‌اپ."""
    footer = ''  # فوتر فقط دست AIDA Assistant است؛ ماشین هیچ فوتر نمی‌سازد و footer_html بچ قدیمی نادیده گرفته می‌شود.
    r = rules or {}
    source = r.get('source_fields') if isinstance(r.get('source_fields'), dict) else {}
    editor = r.get('caption_editor') if isinstance(r.get('caption_editor'), dict) else {}
    legacy = r.get('caption_segments') if isinstance(r.get('caption_segments'), dict) else {}
    ed = {'title': 'keep', 'body': 'keep', 'keywords': 'drop', 'junk': 'drop',
          'mentions': 'keep', 'page_name': 'keep', 'post_link': 'link', 'coauthors': 'keep',
          'hashtags': 'keep', 'footer': 'keep', **legacy, **editor}
    layout = norm_caption_layout(r.get('caption_layout'))
    only_tags = bool(r.get('only_tags'))
    explicit = norm_caption_pieces(r.get('caption_pieces'))
    tag_text = ' '.join(hashtags) if hashtags is not None else re.sub(r'<[^>]+>', '', hashtag_html or '').strip()

    def default_keep(base):
        if base in ('title', 'body', 'keywords', 'junk'):
            return source.get('text', True) and not only_tags and ed.get(base) != 'drop'
        if base == 'custom':
            return not only_tags and bool(layout['custom_text'].strip())
        if base == 'mentions':
            return bool(source.get('mentions'))
        if base == 'coauthors':
            return bool(source.get('coauthors'))
        if base == 'page_name':
            return bool(source.get('page_name'))
        if base == 'post_link':
            return bool(source.get('post_link'))
        if base == 'links':
            return source.get('text', True) and not only_tags
        if base == 'hashtags':
            return ed.get('hashtags') != 'drop'
        if base == 'footer':
            return False
        return True

    def rule_of(kind):
        base = piece_base(kind)
        v = layout['custom_style'] if base == 'custom' else ed.get(base)
        dflt = {'keep': default_keep(base),
                'styles': [v] if v in _PIECE_STYLES else [],
                'font': '', 'emoji': '', 'link': v == 'link', 'href': '', 'label': '', 'find': '', 'replace': ''}
        ex = explicit.get(kind) or explicit.get(base)
        return {**dflt, **ex} if ex else dflt

    _useful = {'title', 'body', 'golden', 'custom', 'keywords', 'junk', 'links', 'mentions', 'coauthors', 'page_name', 'post_link', 'hashtags', 'footer'}
    raw_pieces = [x for x in split_caption_pieces(post) if x['base'] in _useful and x['base'] != 'hashtags']
    if isinstance(r.get('golden_sentences'), list) and r['golden_sentences']:
        raw_pieces.append({'kind': 'golden', 'base': 'golden', 'label': 'جملهٔ مشخص‌شده', 'text': '\n'.join(r['golden_sentences'])})
    raw_pieces.append({'kind': 'custom', 'base': 'custom', 'label': PIECE_LABELS['custom'], 'text': layout['custom_text'].strip()})
    raw_pieces.append({'kind': 'hashtags', 'base': 'hashtags', 'label': PIECE_LABELS['hashtags'], 'text': tag_text})
    raw_pieces.append({'kind': 'footer', 'base': 'footer', 'label': PIECE_LABELS['footer'], 'text': ''})
    pieces = [{**x, 'rule': rule_of(x['kind'])} for x in raw_pieces]

    def render(x, strip_quote=False):
        # strip_quote برای ادغام بدنه‌هاست: فقط Blockquote تکه برداشته
        # می‌شود و بقیهٔ قالب همان تکه سر جایش می‌ماند.
        rule = {**x['rule'],
                'styles': [s for s in (x['rule'].get('styles') or [])
                           if s not in ('quote', 'expand')]} \
            if strip_quote else x['rule']
        if not rule['keep'] or not str(x['text'] or '').strip():
            return ''
        if x['base'] == 'hashtags':
            # اگر هشتگ آمادهٔ HTML آمده و فیلد متنی نیست، همان را نگه دار.
            if hashtag_html and not isinstance(hashtag_style, dict) and not rule['find'] and not rule['font']:
                out = hashtag_html
            else:
                out = _format_hashtag_piece(_transform_piece_text(x['text'], rule), hashtag_style)
        elif x['base'] == 'links':
            # لینک با متن دلخواه کاربر (مثل Read Full Article)؛ فونت روی همان متن.
            out = '\n'.join(
                f'<a href="{html.escape(rule.get("href") or u.strip())}">{html.escape(_transform_piece_text(rule.get("label") or u.strip(), rule))}</a>'
                for u in str(x['text']).splitlines())
        elif x['base'] == 'footer':
            out = str(x['text']).replace(rule['find'], rule.get('replace') or '') if rule['find'] else str(x['text'])
        else:
            t = _transform_piece_text(x['text'], rule)
            out = apply_caption_text_rules(t, r.get('caption_text_rules'), r.get('page_caption_text_rules'), post)
        if rule['emoji'] and out:
            out = f"{html.escape(rule['emoji'])} {out}"
        return apply_piece_fields(out, {**rule, 'link': False} if x['base'] == 'links' else rule, post)

    by_base = {}
    for x in pieces:
        by_base.setdefault(x['base'], []).append(x)
    raw_ordered = []
    for base in layout['order']:
        for x in by_base.get(base, []):
            h = render(x)
            if not h:
                continue
            # فقط تکهٔ بدنه با Blockquote/Expandable قابل ادغام است؛ هشتگ و
            # بقیهٔ تکه‌ها هرگز وارد ادغام نمی‌شوند و رشته را قطع می‌کنند.
            quoted = base == 'body' and bool(
                {'quote', 'expand'} & set(x['rule'].get('styles') or []))
            raw_ordered.append((x['kind'], base, h, quoted,
                                render(x, strip_quote=True) if quoted else ''))
    # بدنه‌های پشت‌سرهمِ Blockquote/Expandable یک Blockquote جمع‌شونده
    # می‌شوند و پاراگراف‌ها با خط خالی جدا می‌مانند؛ بدنهٔ تنها دقیقاً همان
    # قالبی را می‌گیرد که برایش تنظیم شده است (همان قرارداد لایو بات).
    ordered = []
    i = 0
    while i < len(raw_ordered):
        if not raw_ordered[i][3]:
            ordered.append(raw_ordered[i][:3])
            i += 1
            continue
        j = i
        while j < len(raw_ordered) and raw_ordered[j][3]:
            j += 1
        group = raw_ordered[i:j]
        if len(group) == 1:
            ordered.append(group[0][:3])
        else:
            inner = '\n\n'.join(x[4] or x[2] for x in group)
            ordered.append((group[0][0], 'body',
                            f'<blockquote expandable>{inner}</blockquote>'))
        i = j

    def join_ordered():
        out = ''
        for i, (k, base, h) in enumerate(ordered):
            if i:
                out += '\n' if base == ordered[i - 1][1] and base in ('body', 'keywords', 'junk') else '\n' * (layout['gap'] + 1)
            out += h
        return out

    final = join_ordered()
    # کپشن بلند: بلندترین تکهٔ معمولی بریده می‌شود؛ هشتگ و فوتر هرگز بریده نمی‌شوند.
    while len(final) > 1024:
        cand = [i for i, (k, base, h) in enumerate(ordered) if base not in ('hashtags', 'footer') and len(h) > 40]
        if not cand:
            final = _clip_html(final, 1024)
            break
        i = max(cand, key=lambda j: len(ordered[j][2]))
        k, base, h = ordered[i]
        ordered[i] = (k, base, _clip_html(h, max(40, len(h) - (len(final) - 1024))))
        final = join_ordered()
    return final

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
