#!/usr/bin/env python3
"""Fetch WeChat (公众号) articles from IMA knowledge base as self-contained HTML.

Battle-tested script. See SKILL.md for full documentation.

Usage:
    python fetch_wechat.py --items items.json --out ./archive
    python fetch_wechat.py --items items.json --out ./archive --filter wechatarticle_

Requires:
    - node (for IMA API call)
    - curl (for fetching WeChat page)
    - Python 3.8+
    - IMA credentials at ~/.config/ima/client_id and ~/.config/ima/api_key
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Mobile/15E148 MicroMessenger/8.0.49(0x18003130) "
    "NetType/WIFI Language/zh_CN"
)

CSS_FIX = """
<style id="wechat-fetch-fix">
/* Override WeChat anti-scrape hidden state */
#js_content { visibility: visible !important; opacity: 1 !important; }
/* Force lazy-loaded images to load (defensive; data-src fix is also in main code) */
img[data-src]:not([src]) { content: attr(data-src); }
</style>
"""

DESKTOP_CSS = """
<style id="wechat-desktop-fix">
/* Desktop layout — override WeChat's mobile autoTypeSetting24psection */
.rich_media_content {
  max-width: 780px !important; margin: 0 auto !important; padding: 0 1em !important;
  font-size: 17px !important; line-height: 1.75 !important; color: #333 !important;
  font-family: -apple-system, "PingFang SC", "Microsoft YaHei", "Helvetica Neue", sans-serif !important;
  word-wrap: break-word !important;
  visibility: visible !important; opacity: 1 !important;
}
.rich_media_content p { margin: 1em 0 !important; padding: 0 !important; text-align: justify !important; }
.rich_media_content h1, .rich_media_content h2, .rich_media_content h3 {
  margin: 1.5em 0 0.5em !important; font-weight: 700 !important; line-height: 1.4 !important;
}
.rich_media_content img {
  max-width: 100% !important; height: auto !important;
  display: block !important; margin: 1em auto !important; visibility: visible !important;
}
.rich_media_content pre, .rich_media_content code {
  font-family: "SFMono-Regular", "Consolas", "Menlo", monospace !important;
  background: #f4f4f4 !important; padding: 0.2em 0.4em !important;
  border-radius: 3px !important; font-size: 0.9em !important;
}
.rich_media_content blockquote {
  border-left: 4px solid #ddd !important; padding-left: 1em !important;
  margin: 1em 0 !important; color: #666 !important; background: #f9f9f9 !important;
}
.rich_media_content a { color: #576b95 !important; text-decoration: none !important; }
.rich_media_content a:hover { text-decoration: underline !important; }
.rich_media_content table { border-collapse: collapse !important; width: 100% !important; margin: 1em 0 !important; }
.rich_media_content table td, .rich_media_content table th { border: 1px solid #ddd !important; padding: 0.5em !important; }
.rich_media_content ul, .rich_media_content ol { padding-left: 2em !important; margin: 1em 0 !important; }
/* Hide mobile-only chrome */
.rich_media_tool_area, #js_temp_bottom_area, .rich_media_area_extra { display: none !important; }
</style>
"""

# Codes that mean "try again later" — exponential backoff
RETRY_CODES = {200001, 220021, 429, 503}


def safe(name: str) -> str:
    """Sanitize filename: strip illegal chars, truncate to 80 chars, keep CJK."""
    s = re.sub(r'[\\/:*?"<>|\n\r\t]', '_', name)[:80]
    return s.strip('_') or 'untitled'


def get_url(media_id: str, max_retry: int = 8) -> str | None:
    """Step 1: ask IMA for the WeChat URL via get_media_info.

    Returns None if quota exhausted, file rejected, or no URL available.
    """
    for attempt in range(1, max_retry + 1):
        node_script = f"""
const {{imaApi}} = require('/home/ubuntu/skills/ima-skills/ima_api.cjs');
(async () => {{
  try {{
    const t = await imaApi('openapi/wiki/v1/get_media_info', {{media_id: '{media_id}'}});
    process.stdout.write(t);
  }} catch (e) {{
    process.stdout.write(JSON.stringify({{code: -1, msg: e.message}}));
  }}
}})();
"""
        r = subprocess.run(
            ['node', '-e', node_script],
            capture_output=True, text=True, timeout=30,
        )
        try:
            obj = json.loads(r.stdout)
        except json.JSONDecodeError:
            print(f"   ⚠️  bad JSON: {r.stdout[:200]}")
            time.sleep(2 * attempt)
            continue

        code = obj.get('code')
        if code in RETRY_CODES:
            wait = min(30, 3 * attempt)
            print(f"   ⏳ code {code} (rate limited), sleeping {wait}s [{attempt}/{max_retry}]")
            time.sleep(wait)
            continue

        if code != 0:
            print(f"   ❌ code {code}: {obj.get('msg', '?')[:80]}")
            return None

        url = (obj.get('data') or {}).get('url_info', {}).get('url')
        return url

    return None  # exhausted retries


def fetch_html(url: str) -> str | None:
    """Step 2: GET the WeChat page with mobile MicroMessenger UA."""
    r = subprocess.run(
        [
            'curl', '-sS', '-L', '--max-time', '60',
            '-A', UA,
            '-H', 'Referer: https://mp.weixin.qq.com/',
            url,
        ],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        print(f"   ⚠️  curl exit {r.returncode}: {r.stderr[:100]}")
        return None
    if len(r.stdout) < 1000:
        print(f"   ⚠️  response too small ({len(r.stdout)} bytes) — likely stripped")
        return None
    return r.stdout


def inject_css_fix(html: str) -> str:
    """Inject CSS overrides in <head>, leave body untouched.

    Two fixes applied:
    1. wechat-fetch-fix — force #js_content visible (anti-scrape override)
    2. wechat-desktop-fix — desktop layout (override mobile autoTypeSetting)

    Idempotent: skips if fix marker already present.
    """
    if 'wechat-fetch-fix' in html and 'wechat-desktop-fix' in html:
        return html
    combined = CSS_FIX + DESKTOP_CSS
    if '<head>' in html:
        return html.replace('<head>', '<head>\n' + combined, 1)
    if '<html>' in html:
        return html.replace('<html>', '<html>\n<head>' + combined + '</head>', 1)
    # last-resort: prepend
    return combined + html


def fix_lazy_images(html: str) -> str:
    """data-src → src so images load without JavaScript."""
    return re.sub(
        r'<img([^>]*?)data-src="([^"]+)"',
        r'<img\1src="\2"',
        html,
    )


def remove_cover(html: str) -> tuple[str, int]:
    """Strip cover image elements (immersive + legacy). Returns (html, removed_count).

    Removes:
    1. <div id="js_row_immersive_cover_img"> — immersive cover container
    2. <img alt="cover_image"> — any cover image by alt attribute
    3. <div id="js_row_immersive_stream_wrap"> — entire immersive stream wrapper
    4. <div id="js_row_immersive_stream_mask"> — immersive mask overlay
    5. <div class="rich_media_thumb"> — legacy cover container

    Idempotent: safe to call multiple times.
    """
    removed = 0
    patterns = [
        r'<div[^>]*id="js_row_immersive_cover_img"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_row_immersive_stream_wrap"[^>]*>.*?</div>\s*</div>\s*',
        r'<div[^>]*id="js_row_immersive_stream_mask"[^>]*>.*?</div>\s*',
        r'<img[^>]*alt="cover_image"[^>]*>\s*',
        r'<div[^>]*class="[^"]*rich_media_thumb[^"]*"[^>]*>.*?</div>\s*',
    ]
    for pat in patterns:
        html, n = re.subn(pat, '', html, flags=re.DOTALL)
        removed += n
    return html, removed


# Noise stripping — three levels
NOISE_LEVELS = {
    'safe': [
        r'<div[^>]*id="js_article_bottom_bar"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_pc_qr_code"[^>]*>.*?</div>\s*',
        r'<div[^>]*class="[^"]*qr_code[^"]*"[^>]*>.*?</div>\s*',
        r'<div[^>]*class="[^"]*advertise[^"]*"[^>]*>.*?</div>\s*',
        r'<div[^>]*class="[^"]*ad-container[^"]*"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_reward_alert"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_loading"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_adtipp"[^>]*>.*?</div>\s*',
    ],
    'normal': [
        r'<div[^>]*id="meta_content"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_profile_card"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_novel_card"[^>]*>.*?</div>\s*',
        r'<div[^>]*class="[^"]*appmsg_author[^"]*"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_share_notice"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_tags"[^>]*>.*?</div>\s*',
    ],
    'strict': [
        r'<span[^>]*id="copyright_logo"[^>]*>.*?</span>\s*',
        r'<div[^>]*id="js_related_area"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_comment_area"[^>]*>.*?</div>\s*',
        r'<div[^>]*id="js_history"[^>]*>.*?</div>\s*',
        r'<div[^>]*class="[^"]*appmsg_card[^"]*"[^>]*>.*?</div>\s*',
        r'<div[^>]*class="[^"]*related_pic[^"]*"[^>]*>.*?</div>\s*',
    ],
}


def strip_element_by_id(html: str, elem_id: str) -> tuple[str, int]:
    """Remove ALL <div id="elem_id">...</div> blocks (handles nesting).

    Uses a manual counter to match balanced <div>...</div> pairs.
    """
    open_tag = f'<div'
    close_tag = '</div>'
    removed = 0
    while True:
        # find the start tag
        m = re.search(rf'<div[^>]*\bid="{re.escape(elem_id)}"[^>]*>', html)
        if not m:
            break
        start = m.start()
        # find matching closing </div> by counting
        depth = 0
        i = m.end()
        match_end = -1
        while i < len(html):
            # find next <div or </div
            nxt = re.search(r'<(/?)div[\s>]', html[i:])
            if not nxt:
                break
            is_close = nxt.group(1) == '/'
            abs_pos = i + nxt.start()
            if is_close:
                depth -= 1
                if depth == 0:
                    match_end = abs_pos + len('</div>')
                    break
            else:
                depth += 1
            i = abs_pos + 1
        if match_end == -1:
            break  # unbalanced, give up
        html = html[:start] + html[match_end:]
        removed += 1
    return html, removed


def strip_noise(html: str, level: str = 'safe') -> tuple[str, int]:
    """Strip noise elements. Returns (html, removed_count). Cumulative levels.

    Pass level='normal' to also strip 'normal' rules. Pass 'strict' for all.
    """
    if level not in NOISE_LEVELS:
        raise ValueError(f"Unknown level: {level}. Use 'safe', 'normal', or 'strict'.")
    removed = 0

    # ID-based removals (need nesting-aware)
    id_rules = {
        'safe': [
            'js_article_bottom_bar', 'js_pc_qr_code', 'js_reward_alert',
            'js_loading', 'js_adtipp',
        ],
        'normal': [
            'meta_content', 'js_profile_card', 'js_novel_card',
            'js_share_notice', 'js_tags',
        ],
        'strict': [
            'js_related_area', 'js_comment_area', 'js_history',
        ],
    }
    # Class-based removals (simple patterns)
    class_rules = {
        'safe': [
            (r'<div[^>]*class="[^"]*qr_code[^"]*"[^>]*>.*?</div>\s*', 'qr_code'),
            (r'<div[^>]*class="[^"]*advertise[^"]*"[^>]*>.*?</div>\s*', 'ad-container'),
            (r'<div[^>]*class="[^"]*ad-container[^"]*"[^>]*>.*?</div>\s*', 'ad-container'),
        ],
        'normal': [
            (r'<div[^>]*class="[^"]*appmsg_author[^"]*"[^>]*>.*?</div>\s*', 'appmsg_author'),
        ],
        'strict': [
            (r'<div[^>]*class="[^"]*appmsg_card[^"]*"[^>]*>.*?</div>\s*', 'appmsg_card'),
            (r'<div[^>]*class="[^"]*related_pic[^"]*"[^>]*>.*?</div>\s*', 'related_pic'),
            # H5 推荐卡片（喜欢此内容的人还喜欢）— 用 lazy 模式跨多行
            (r'<mp-msg-cards[^>]*>.*?</mp-msg-cards>', 'mp-msg-cards'),
            (r'<mp-msg-cards[^>]*/>', 'mp-msg-cards-self-closing'),
            (r'<mp-related-articles[^>]*>.*?</mp-related-articles>', 'mp-related-articles'),
            (r'<mp-related-articles[^>]*/>', 'mp-related-articles-self-closing'),
            (r'<mp-article-by-categories[^>]*>.*?</mp-article-by-categories>', 'mp-article-by-categories'),
            (r'<mp-article-by-categories[^>]*/>', 'mp-article-by-categories-self-closing'),
            # H5 卡片容器（div wrap）
            (r'<div[^>]*class="[^"]*msg_cards[^"]*"[^>]*>.*?</div>\s*', 'msg_cards'),
            (r'<div[^>]*class="[^"]*related_articles[^"]*"[^>]*>.*?</div>\s*', 'related_articles'),
        ],
    }
    # Span-based
    span_rules = {
        'strict': [
            (r'<span[^>]*id="copyright_logo"[^>]*>.*?</span>\s*', 'copyright_logo'),
        ],
    }

    order = ['safe']
    if level in ('normal', 'strict'):
        order.append('normal')
    if level == 'strict':
        order.append('strict')

    for lvl in order:
        for eid in id_rules[lvl]:
            html, n = strip_element_by_id(html, eid)
            removed += n
        for pat, _name in class_rules[lvl]:
            html, n = re.subn(pat, '', html, flags=re.DOTALL)
            removed += n
        for pat, _name in span_rules.get(lvl, []):
            html, n = re.subn(pat, '', html, flags=re.DOTALL)
            removed += n
    return html, removed


def verify_fix(html: str) -> dict:
    """Quick sanity check: did the fix actually take effect?"""
    body_text = re.sub(r'<[^>]+>', '', html)
    body_len = len(body_text.strip())
    has_fix = 'wechat-fetch-fix' in html
    has_visibility_hidden = 'visibility: hidden' in html  # original anti-scrape
    img_count = len(re.findall(r'<img\s', html))
    return {
        'body_text_len': body_len,
        'has_fix_marker': has_fix,
        'has_original_hidden': has_visibility_hidden,
        'img_count': img_count,
        'size_kb': len(html) // 1024,
    }


def verify_fix(html: str) -> dict:
    """Quick stats for single-URL mode."""
    body_text = re.sub(r'<[^>]+>', '', html)
    img_pattern = re.compile(r'<img\s')
    return {
        'size_kb': len(html) // 1024,
        'body_text_len': len(body_text.strip()),
        'img_count': len(img_pattern.findall(html)),
    }


def main():
    p = argparse.ArgumentParser(
        description="Fetch WeChat articles from IMA KB to local HTML files.",
    )
    p.add_argument('--items', help='IMA KB items JSON file (array of {media_id, title, ...})')
    p.add_argument('--out', required=True, help='output directory for HTML files')
    p.add_argument('--url', help='single WeChat article URL (no IMA needed)')
    p.add_argument('--filter', default='wechatarticle_',
                   help='only fetch items whose media_id starts with this '
                        '(default: wechatarticle_)')
    p.add_argument('--delay', type=float, default=3.0,
                   help='seconds between fetches (default: 3.0, be polite)')
    p.add_argument('--limit', type=int, default=0,
                   help='max articles to fetch (0 = unlimited)')
    p.add_argument('--noise-level', default='safe', choices=['safe', 'normal', 'strict'],
                   help='noise stripping level: safe (default, minimal) / normal / strict (only body)')
    args = p.parse_args()

    # Mode 1: single URL (no IMA needed)
    if args.url:
        url = args.url
        # Derive filename from URL or use a default
        title_slug = safe(re.sub(r'[^a-zA-Z0-9_]+', '_', url.split('/')[-1])[:60]) or 'article'
        out_path = Path(args.out)
        if out_path.is_dir() or args.out.endswith('/'):
            out_path.mkdir(parents=True, exist_ok=True)
            out_path = out_path / f"{title_slug}.html"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        print(f"🔗 Fetching: {url}")
        html = fetch_html(url)
        if not html:
            sys.exit("❌ fetch failed")
        html = fix_lazy_images(html)
        html, _ = remove_cover(html)
        html, _ = strip_noise(html, args.noise_level)
        html = inject_css_fix(html)
        out_path.write_text(html, encoding='utf-8')
        v = verify_fix(html)
        print(f"✅ Saved: {out_path}")
        print(f"   {v['size_kb']} KB, {v['body_text_len']} body chars, {v['img_count']} imgs")
        return

    # Mode 2: IMA items JSON (batch)
    if not args.items:
        sys.exit("❌ Provide either --url (single) or --items (batch from IMA)")
    if not Path(args.items).exists():
        sys.exit(f"❌ Items file not found: {args.items}")
    items = json.load(open(args.items, encoding='utf-8'))
    print(f"📦 Loaded {len(items)} items from {args.items}")

    # Filter
    targets = [it for it in items if args.filter in str(it.get('media_id', ''))]
    print(f"🎯 Found {len(targets)} items matching filter '{args.filter}'\n")

    if args.limit:
        targets = targets[:args.limit]
        print(f"⚠️  Limited to first {args.limit}\n")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ok, fail, skipped = 0, 0, 0
    failures = []

    for i, it in enumerate(targets, 1):
        mid = it.get('media_id', '')
        title = safe(it.get('title', mid))
        out_path = out / f"{i:03d}_{title}.html"

        # Skip already-fetched
        if out_path.exists():
            existing = out_path.read_text(errors='ignore')
            if 'wechat-fetch-fix' in existing:
                print(f"[{i:03d}/{len(targets)}] ⏭  {title} (already fetched)")
                skipped += 1
                continue

        print(f"[{i:03d}/{len(targets)}] 🔗 {title}")
        url = get_url(mid)
        if not url:
            print(f"   ❌ no url (quota exhausted or file rejected)")
            fail += 1
            failures.append({'i': i, 'title': title, 'reason': 'no url from IMA'})
            time.sleep(args.delay)
            continue

        html = fetch_html(url)
        if not html:
            print(f"   ❌ fetch failed")
            fail += 1
            failures.append({'i': i, 'title': title, 'reason': 'curl failed'})
            time.sleep(args.delay)
            continue

        # Apply fixes
        html = fix_lazy_images(html)
        html, _ = remove_cover(html)
        html, _ = strip_noise(html, args.noise_level)
        html = inject_css_fix(html)

        # Verify
        v = verify_fix(html)
        if v['body_text_len'] < 200:
            print(f"   ⚠️  body text only {v['body_text_len']} chars — fix may not have worked")
            print(f"       stats: {v}")

        out_path.write_text(html, encoding='utf-8')
        print(f"   ✅ {v['size_kb']} KB, {v['body_text_len']} body chars, "
              f"{v['img_count']} imgs")
        ok += 1
        time.sleep(args.delay)

    # Summary
    print(f"\n{'='*50}")
    print(f"✅ Done: {ok} fetched, {skipped} skipped, {fail} failed "
          f"(of {len(targets)} targets)")
    if failures:
        print(f"\n❌ Failures ({len(failures)}):")
        for f in failures:
            print(f"   [{f['i']:03d}] {f['title']}: {f['reason']}")
    print(f"\n📂 Output: {out.absolute()}")


if __name__ == '__main__':
    main()
