# BATCH.md — قراردادِ batch برای ماشینِ insta

این ریپو **عمومی** است. هیچ هویت کانال (برند/یوزرنیم/CTA/لینک) در کد نیست؛
همه‌چیز در batch می‌آید. این سند «تک‌منبعِ چیزی‌ست که بات می‌فرستد».

## ۱) شناسه‌ها

```
batch["kind"]  == "insta"              # ثابت KIND در scripts/process_batch.py
ack: /ack <batch_id> <idx> <status>...  # پروتکل ack (بخش ۵)
```

> منبعِ این ماشین «اینستاگرام» است. کانال‌ها اسم ماشین نیستند.
> پست‌ها داخل خودِ batch می‌آیند (بیرون‌رفتنیِ Apify : لینک‌های CDN).

## ۲) فیلدهای پایه

| فیلد | نوع | یعنی چه |
|---|---|---|
| `batch_id` | str | شناسه‌ی batch (در ack ها برمی‌گردد) |
| `kind` | str | باید `insta` باشد |
| `dry` | bool | فقط برنامه + کپشن + لاگ؛ هیچ ارسالی/تغییری |
| `branch` | str | نام گره‌ی این اجرا (اختیاری) |
| `target_chat_id` | str/int | کانال مقصد ارسال (الزامی) |
| `footer_html` | str | فوتر فقط دست AIDA Assistant است؛ ماشین هیچ فوتر نمی‌سازد و footer_html بچ قدیمی نادیده گرفته می‌شود. |
| `brand_tag` | str | برندتگ انتهای هشتگ‌ها (اختیاری) |
| `sent` | list[str] | شناسه‌های ارسال‌شده‌ی قبلی (برای dedup) |
| `posts` | list[dict] | پست‌های اینستاگرام — هر پست پایین تعریف می‌شود |
| `post_rules` | dict | قواعد پردازشِ مشترک همه‌ی پست‌ها |
| `channel_rules` | dict | قانون کانال: `media_type`، `inclusion_rules` (اولویت)، `hashtag_system`، `source_fields`، `caption_editor` |
| `caption` | dict | تنظیم قالب کپشن کانال از جمله `hashtag_style` (plain/quote/expand + emoji) |
| `schedule_gap_min` | int | فاصله‌ی دقیقه از now برای ارسال پست‌ها (بدون = فوری) |

## ۳) هر پست (`posts[]`)

| فیلد | نوع | یعنی چه |
|---|---|---|
| `idx` | int | شماره‌ی پست (در ack ها برمی‌گردد) — اختیاری، وگرنه ترتیبِ حلقه |
| `shortcode` | str | کد پست اینستاگرام (هویتِ dedup — `ig:<shortcode>`) |
| `caption` | str | کپشن اصلیِ پست |
| `media_items` | list[dict] | هر مورد: `{"url": "...", "type": "photo"|"video", "audio_url"?}` (لینک CDN) |
| `type` / `productType` | str | نوع پست Apify (Image/Video/Sidecar، feed/clips/igtv/carousel_container) |
| `hashtags` / `mentions` | list[str] | هشتگ/منشن جدا از Apify |
| `ownerUsername` / `owner` | str | صاحب پست (Collab: صاحب اصلی) |
| `coauthorProducers` / `taggedUsers` | list[dict] | همکارهای Collab با `username` |
| `alt` | str | متن جایگزین عکس (لایهٔ هشتگ‌ساز) |
| `rules` | dict | قواعد همان پیج (روی قواعد کانال می‌نشیند) |
| `when` | str | زمان ارسال ISO (اختیاری) |

## ۴) قواعد پردازش (`post_rules`)

همه‌ی پست‌ها با یک `post_rules` مشترک پردازش می‌شوند (مخصوص کانال نیست):

| کلید | پیش‌فرض | یعنی چه |
|---|---|---|
| `media_type` + `media_type_scope: page` | — | انتخاب مدیای همان پیج: `photo` فقط عکس، `video` فقط ویدیو، `both` هر دو؛ بر انتخاب کانال برنده است و کد ack آن `page_media_type:<حالت>` است |
| `skip_video` | false | سازگاری قدیمی: معادل `media_type: photo` |
| `only_tags` | false | کپشن فقط هشتگ، بدون متن (بر متنِ source_fields مقدم است) |
| `crop_photo_side` / `crop_video_side` | none | top/bottom/both/none |
| `crop_photo_pct` / `crop_video_pct` / `crop_bottom_pct` | 0 | در بچ **کسر** است: ۰٫۰۱ یعنی ۱٪، ۰٫۱۵ یعنی ۱۵٪ (UI بات درصد نشان می‌دهد و هنگام ساخت بچ تبدیل می‌کند) |
| `trim_start_sec` / `trim_end_sec` | 0 | برش زمانی ویدیو از اول/آخر (ثانیه) |
| `drop_first` / `drop_last` | 0 | حذف مدیای اول/آخر آلبوم (اگر چیزی نماند، آلبوم دست‌نخورده می‌ماند) |
| `hashtag_override` | [] | اصلاح دستی هشتگ پیج؛ خالی/نامعتبر یعنی ساخت خودکار لایه‌ای |

## ۵) ack به گروه

```
/ack <batch_id> item <idx> sent     <code|-> <when>   ارسال شد (when = schedule یا now یا dry)
/ack <batch_id> item <idx> skipped  <code>   -        رد شد (no_media/page_media_type:…/duplicate/media_type:…/must_not_go:…/ad/…)
/ack <batch_id> item <idx> failed   <err>    -        ارسال ناموفق
/ack <batch_id> done                                   پایانِ قابل‌اعتماد
```

- `when` به‌صورت UTC: `YYYYMMDDTHHMMZ` یا `now` (اگر فوری).
- dedup: shortcodeِ قبلاً اعلام‌شده در `sent` → `skipped duplicate` بدون دانلود.
- dry-run: هر پست آماده، ack «sent» با when="dry" و همان code واقعی (قانون برنده/`hashtag_fallback`) می‌گیرد؛ هیچ دانلود/ارسالی نمی‌شود و تکراریِ داخل بچ هم `skipped duplicate` می‌گیرد.
- code ارسال واقعی هم قانون برنده و `hashtag_fallback` را دارد (نه همیشه `-`).

## ۶) قرارداد کپشن

کپشن از تکه‌ها (تیتر/بدنه/کلمهٔ کلیدی/هرز) + منبع‌های روشن (متن/هشتگ/منشن/اسم پیج/لینک/Collab) + هشتگ‌ساز لایه‌ای + فوتر ساخته می‌شود.
سقف ۱۰۲۴ کاراکتر؛ **بدنه** بریده می‌شود و هشتگ/برند/فوتر هرگز بریده نمی‌شوند و HTML سالم بسته می‌شود.

## ۷) اسرار (Secrets)

فقط در env/GitHub Actions: `TG_API_ID`, `TG_API_HASH`, `TG_SESSION_STRING`, `BATCH_CHAT_ID` (الزامی)؛
`IG_PROXY_URL`, `CURL_CFFI_IMPERSONATE`, `IG_COOKIE` (اختیاری). هیچ‌کدام در batch نیست.
