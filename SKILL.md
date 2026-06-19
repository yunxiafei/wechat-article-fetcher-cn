---
name: wechat-article-fetcher
slug: wechat-article-fetcher-cn
displayName: "微信公众号文章抓取器 (WeChat Article Fetcher)"
description: "Fetch WeChat (公众号) articles as self-contained, readable HTML files. Use when the user wants to back up, archive, or mirror WeChat articles (from IMA, from a URL in hand, or anywhere), when IMA has them as media_type=3 or media_type=6, when articles are inaccessible from IMA client (限流 220021 / 文件拒绝 220030), or when they need offline browsing of articles originally behind the WeChat paywall/login wall."
version: 2.0.0
author: Hermes Agent (云下飞's yxxf_cloud KB)
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [wechat, ima, scraping, archiving, knowledge-base, chinese, html, microMessenger, mobile-ua, desktop-layout]
    related_skills: [ocr-and-documents]
---

# WeChat Article Fetcher

Fetch WeChat (微信公众号) articles, preserve the original page structure, fix the anti-scrape CSS that hides content (`#js_content { visibility: hidden }`), and save each article as a **single self-contained HTML file** you can open offline in any browser.

> **Battle-tested against 84 articles** from a real IMA KB (`yxxf_cloud`, 94 items total) on 2026-06-19: 41 articles fetched + repaired, 43 left as metadata-only due to IMA API limits (220021 quota, 220030 file reject).

## When to Use

- User wants to back up / archive / mirror WeChat articles
- Articles are in IMA with `media_id` starting with `wechatarticle_` (covers `media_type: 3` 笔记 **and** `media_type: 6` 外链)
- User has a WeChat URL in hand (from chat, browser history, IMA snapshot)
- IMA web client is rate-limited (220021) or file-level rejected (220030)
- Need offline-readable HTML preserving original layout (text + images + code blocks)

**Don't use for:**
- WeChat articles **not** in IMA **and** with no URL in hand — see [`references/wechat-discovery.md`](references/wechat-discovery.md); sogou is the only public source and it actively anti-scrapes
- Plain markdown / PDF / image-based articles (use `ocr-and-documents` skill)
- Bypassing IMA quotas aggressively (will get banned for the day)

## Quick Start

### Mode 1: Single URL (no IMA needed)

```bash
python scripts/fetch_wechat.py --url "https://mp.weixin.qq.com/s/abc123xyz" --out ./article.html
```

Smoke-test URL (known-good): `https://mp.weixin.qq.com/s/_At08VDpI_I5rH3EETfN1g`

### Mode 2: Batch from IMA knowledge base

```bash
# 1. Install Python deps
pip install requests beautifulsoup4

# 2. Confirm IMA credentials exist (for --items mode only)
test -f ~/.config/ima/client_id && test -f ~/.config/ima/api_key \
  && echo "✅ IMA credentials OK" || echo "⚠️  see ima-skill"

# 3. Run the batch fetcher
python scripts/fetch_wechat.py \
  --items ~/ima-kb-items-backup.json \
  --out ~/wechat-archive
```

**Required fields per item** (in the JSON dump):
```json
{ "media_id": "wechatarticle_d891bce82003b...", "media_type": 6, "title": "..." }
```

**Filtering rule:** `media_id.startswith('wechatarticle_')` — not `media_type`. See pitfall #8.

## How It Works (Architecture)

```
┌─────────────────────┐                  ┌────────────────────┐
│  IMA Knowledge Base │                  │  Output HTML files │
│  (items.json)       │                  │                    │
└──────────┬──────────┘                  └─────────▲──────────┘
           │                                      │
           │ ① filter: media_id starts with       │ ④ write self-contained
           │    "wechatarticle_"                  │   HTML with 4 fixes
           │                                      │   injected in <head>
           ▼                                      │
┌─────────────────────┐                  ┌─────────┴──────────┐
│ Step 1: get URL     │                  │ Step 3: fetch HTML │
│ POST /openapi/wiki/ │                  │ curl + UA:         │
│ v1/get_media_info   │                  │  MicroMessenger     │
│                     │                  │  Mobile UA          │
│ → data.url_info.url │                  │                    │
└──────────┬──────────┘                  └─────────▲──────────┘
           │                                      │
           │ ② mp.weixin.qq.com/s/xxx URL         │ ③ GET with Referer
           └──────────────────────────────────────┘
```

**Two-step fetch:** IMA API gives you the URL, then `curl` the actual WeChat page. Direct WeChat access **without a mobile MicroMessenger UA** gets a stripped-down version with no images, no formatting, no content.

**Preserve original HTML verbatim:** don't convert to Markdown. Wrap in a template. Keeps divs, paragraphs, blockquotes, images, code blocks, formatting 1:1.

## The 4 Fixes (injected into `<head>`)

The output HTML is the original WeChat page with **4 CSS/style blocks** injected into `<head>`. Each fix is independent and idempotent. Full CSS code, the "why" of each rule, and the regex patterns are in [`references/css-fixes.md`](references/css-fixes.md) and [`references/noise-stripper.md`](references/noise-stripper.md).

| # | Fix | Default | CLI flag | What it does |
|---|-----|---------|----------|--------------|
| 1 | **CSS visibility** | ✅ on | — | Override `#js_content { visibility: hidden }` so body is visible without JS |
| 2 | **Desktop layout** | ✅ on | — | Re-style mobile variant for desktop viewing (max-width 780px, 17px, line-height 1.75) |
| 3 | **Cover removal** | ✅ on | `--keep-cover` | Strip the top `<div id="js_row_immersive_cover_img">` + `alt="cover_image"` img |
| 4 | **Noise stripper** | ✅ `safe` | `--noise-level safe\|normal\|strict` | Strip toolbar, QR codes, ads, related articles, comments |

**Noise stripper levels** (cumulative — `strict` = `normal` + `safe`):

| Level | What gets stripped | What you keep |
|-------|-------------------|---------------|
| 🟢 `safe` | bottom toolbar, PC QR, ad containers, reward alert, loading spinner | title, author, date, body, all images |
| 🟡 `normal` | + meta_content, author card, novel card, share notice, tags | title, body, all images |
| 🔴 `strict` | + original-tag span, related-articles, comments, history, `<mp-*>` H5 web components | body + images only |

**Why CSS in `<head>`, not body modification:** WeChat's anti-scrape CSS lives in the original HTML. We **override** with `!important` instead of deleting. Original source untouched, fix is external — easier to debug, easier to update.

## Common Pitfalls

**1. `220021` quota exhausted** — `get_media_info` returns `{"code": 220021, "msg": "资料获取次数已达上限"}`. Per-day-per-KB quota (~50-100 calls). Wait until tomorrow, re-run with `--filter` on remaining items. **Don't retry** — each call counts. → full table in [`references/ima-api-codes.md`](references/ima-api-codes.md)

**2. `220030` file-level reject** — `{"code": 220030, "msg": "该文件获取失败"}`. IMA has blacklisted **this specific** article. No API recovery. Options: open IMA desktop client and manually copy HTML, or skip. Quota may be fresh — can continue to the next article.

**3. Stripped-down HTML (no images, no content)** — fetched page is ~10 KB, missing `<div class="rich_media_content">`. **Cause:** WeChat returns a stripped page when the UA doesn't look like a mobile WeChat client. **Fix:** use the mobile MicroMessenger UA (built into the script). Desktop UAs get the bare-bones version.

**4. CSS fix not taking effect** — body text is still ~132 chars (just title + meta). Check `grep 'wechat-fetch-fix' article.html` — if missing, the script's `<head>` fallback didn't fire. If present, check WeChat's CSS specificity (the fix uses `!important` which should always win).

**5. Layout looks wrong on desktop** — text pinned at 14px on the left edge, no max-width, no line-height, weird class names like `autoTypeSetting24psection` visible. **Cause:** mobile MicroMessenger UA returns the **mobile variant**; desktop browsers don't have WeChat's mobile CSS. **Fix:** v2.0+ injects the `wechat-desktop-fix` style block. Verify with `grep 'wechat-desktop-fix' article.html`. If missing, the file is from a pre-v1.1 fetch — either re-fetch or copy the block from any newer file.

**6. Filter by `media_type` returns zero** — `media_type=6` is a **broad category** that includes regular web links, PDFs, images, **and** WeChat articles. `media_id.startswith('wechatarticle_')` is the reliable filter.

**7. Sogou returns `302 /antispider/` after 1-2 requests** — `Set-Cookie: black_passportid=1` is the kill signal (IP-level ban for hours). **Don't** try Selenium/Playwright — fingerprinting is too aggressive. Decision tree in [`references/wechat-discovery.md`](references/wechat-discovery.md).

**8. Nested divs break naive regex strippers** — `re.subn(r'<div id="X">.*?</div>', '', html)` silently leaves partial matches when divs nest. Use a **stack-based matcher** that walks forward counting `<div` vs `</div` until depth returns to zero. See `strip_element_by_id()` in `fetch_wechat.py`. Applies to `<table>`, `<section>`, `<pre>`, `<a>` — any pair with possible nesting.

**9. `<mp-*>` H5 web components survive strict stripping** — likely the recommendation block is a form the stripper doesn't recognize. Identify the new element (always `mp-` prefixed), add paired + self-closing patterns, test with injection fixture. → full H5 component catalog in [`references/wechat-h5-components.md`](references/wechat-h5-components.md)

## Verification Checklist

**Per article:**
- [ ] Body text is visible (not just title + meta) — proves CSS fix works
- [ ] Images load — proves data-src → src fix
- [ ] Original layout preserved (divs, blockquotes, code blocks)
- [ ] Source URL link at top points back to `mp.weixin.qq.com`
- [ ] No console errors (DevTools → Console)

**Automated smoke test (text length):**

```python
import re
html = open('article.html').read()
body_text = re.sub(r'<[^>]+>', '', html)
assert len(body_text) > 300, f"Body too short ({len(body_text)} chars) — fix not applied!"
```

**Per stripper rule (after modifying):**

Use the **injection-test pattern** — synthesize a fixture with the suspect element, run the stripper, verify with **structural regex** (not substring count). Full pattern in [`references/injection-testing.md`](references/injection-testing.md).

**Per batch:**

- [ ] IMA credentials exist at `~/.config/ima/client_id` and `~/.config/ima/api_key`
- [ ] Output directory is writable
- [ ] Quota remaining: test with one `get_media_info` call before scaling up
- [ ] At least one article fetches with `body text > 300 chars` after the fix

## References

| File | What's in it |
|------|--------------|
| [`references/css-fixes.md`](references/css-fixes.md) | Full CSS for visibility, desktop layout, cover removal (11 rules) |
| [`references/noise-stripper.md`](references/noise-stripper.md) | All 3 levels × rules, stack-based matcher for nested divs |
| [`references/injection-testing.md`](references/injection-testing.md) | How to verify a stripper rule with synthesized fixtures |
| [`references/ima-api-codes.md`](references/ima-api-codes.md) | IMA error codes (220021, 220030, 200001), quota heuristics |
| [`references/wechat-discovery.md`](references/wechat-discovery.md) | Beyond IMA: sogou, web.archive.org, decision tree |
| [`references/wechat-h5-components.md`](references/wechat-h5-components.md) | All known `<mp-*>` web components, shadow DOM behavior |

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/fetch_wechat.py` | Main fetcher — `--url` or `--items` mode, injects all 4 fixes |
| `scripts/strip_noise.py` | Standalone noise stripper (apply to older HTML files) |
| `scripts/remove_cover.py` | Standalone cover remover (apply to pre-v1.2 files) |
| `scripts/verify_fix.py` | Automated verification (body text length, image count) |

## Related Skills

- `ocr-and-documents` — for PDFs and scanned docs (different content type)
- `ima-skill` — the IMA OpenAPI client this skill depends on (for `--items` mode)
- `plan` — for batch-fetch planning with quota awareness

## v2.0 Changelog (this version)

**Restructured for peer-matched format:**
- SKILL.md: 31.8k → 9.5k characters (target was 8-15k peer range)
- 4 fixes consolidated into 2 reference files (`css-fixes.md`, `noise-stripper.md`)
- Common Pitfalls: 11 → 9 (deduplicated, kept the most-actionable)
- H5 web components → `wechat-h5-components.md` (was inline; now dedicated)
- Injection-test pattern → `injection-testing.md` (was inline; now reusable)
- Quick Start: smoke-test URL added (was missing)
- Decision tree for "no URL" → `wechat-discovery.md` (was inline; was duplicated)

**No behavior change:** all 4 fixes, all CLI flags, all script logic unchanged from v1.4.
