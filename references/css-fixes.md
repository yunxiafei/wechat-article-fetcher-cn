# CSS Fixes — Visibility, Desktop Layout, Cover Removal

Three independent CSS fixes injected into `<head>` of the fetched HTML. All three are **idempotent** — running the script twice on the same article is a no-op (each fix checks for its own marker before injecting).

## Fix 1: Visibility Override (the critical one)

WeChat protects articles with a "loading" state that hides content until JS runs:

```css
/* ORIGINAL in WeChat HTML — content invisible without JS */
#js_content { visibility: hidden; opacity: 0 }
```

**Fix (injected at top of `<head>`):**

```css
#js_content { visibility: visible !important; opacity: 1 !important }
img[data-src] { content: attr(data-src) }
```

**Why this works:** Browser loads HTML → sees injected CSS first → overrides WeChat's hidden state → all content + images render immediately, no JS needed.

**What NOT to do:**
- ❌ Delete the original `#js_content` rule (it's a marker; deleting breaks the layout)
- ❌ Wait for JS to run (the page is static once CSS is fixed)
- ❌ Run a headless browser (overkill, slow, gets detected)

**Script logic** (`inject_fix()` in `fetch_wechat.py`):

```python
CSS_FIX = """
<style id="wechat-fetch-fix">
#js_content { visibility: visible !important; opacity: 1 !important }
img[data-src] { content: attr(data-src) }
</style>
"""

def inject_fix(html: str) -> str:
    if 'wechat-fetch-fix' in html:  # idempotent check
        return html
    if '<head>' in html:
        return html.replace('<head>', '<head>\n' + CSS_FIX, 1)
    if '<html>' in html:
        return html.replace('<html>', '<html>\n<head>' + CSS_FIX + '</head>', 1)
    return CSS_FIX + html  # last-resort fallback
```

The `data-src` → `src` fix for lazy-loaded images happens in a separate regex pass:

```python
def fix_lazy_images(html: str) -> str:
    return re.sub(r'<img([^>]*?)data-src="([^"]+)"',
                  r'<img\1src="\2"', html)
```

## Fix 2: Desktop Layout (v1.1+, default on)

The mobile MicroMessenger UA returns the **mobile variant** of the article HTML. You'll see classes like `autoTypeSetting24psection` or `defaultNoSetting` on `rich_media_content`, and the whole page is sized for a 375px viewport. Open that on a desktop browser and the typography looks broken — text pinned to 14px on the left edge, no max-width, no line-height tuned for reading.

**Fix (the `wechat-desktop-fix` style block — 11 rules):**

```css
/* Container: readable line length */
.rich_media_content { max-width: 780px; margin: 0 auto; padding: 24px 16px }
.rich_media { max-width: 780px; margin: 0 auto }

/* Typography */
.rich_media_content p { font-size: 17px; line-height: 1.75; margin: 1.2em 0;
  text-align: justify; font-family: -apple-system, BlinkMacSystemFont,
  "PingFang SC", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif }
.rich_media_content h1, .rich_media_content h2, .rich_media_content h3 {
  font-weight: 600; line-height: 1.4; margin: 1.5em 0 0.8em }
.rich_media_content h1 { font-size: 22px }
.rich_media_content h2 { font-size: 19px }
.rich_media_content h3 { font-size: 17px }

/* Images: centered, not full-bleed */
.rich_media_content img { display: block; max-width: 100%;
  height: auto; margin: 1em auto; border-radius: 4px }

/* Code blocks + blockquotes */
.rich_media_content pre, .rich_media_content code {
  font-family: "SF Mono", Menlo, Consolas, monospace }
.rich_media_content pre { background: #f5f5f5; padding: 12px;
  border-radius: 4px; overflow-x: auto; font-size: 14px; line-height: 1.5 }
.rich_media_content blockquote { border-left: 3px solid #ddd;
  margin: 1em 0; padding: 0.5em 1em; color: #666; background: #fafafa }

/* Tables */
.rich_media_content table { border-collapse: collapse; width: 100%; margin: 1em 0 }
.rich_media_content th, .rich_media_content td { border: 1px solid #ddd;
  padding: 8px 12px; text-align: left }
.rich_media_content th { background: #f5f5f5; font-weight: 600 }

/* Lists */
.rich_media_content ul, .rich_media_content ol { padding-left: 1.5em;
  margin: 1em 0 }
.rich_media_content li { margin: 0.4em 0; line-height: 1.75 }

/* Hide mobile-only chrome (toolbar, etc.) */
.rich_media_tool_area { display: none !important }
```

**Verification:** `grep 'wechat-desktop-fix' article.html` should match once. If missing, the file is from pre-v1.1 — re-fetch with current script, or copy the block from any newer file.

**To skip** (preserve raw mobile HTML): the fix is injected by default with no CLI flag in v2.0. If you need raw mobile HTML, run `curl` manually with the MicroMessenger UA and don't pass through `fetch_wechat.py`. (Was: `--keep-cover` was a flag in earlier versions for cover removal only; desktop fix is always on.)

## Fix 3: Cover Removal (v1.2+, default on)

WeChat articles display a large cover image at the top of the page (the article thumbnail) **outside** the `#js_content` reading area. It's served from `mmbiz.qpic.cn` with `alt="cover_image"`, wrapped in a few container divs:

| Container | What it is |
|-----------|------------|
| `<div id="js_row_immersive_cover_img">` | Immersive cover container (most common) |
| `<div id="js_row_immersive_stream_wrap">` | Wraps the immersive stream including the cover |
| `<div id="js_row_immersive_stream_mask">` | Dark gradient mask over the cover |
| `<img alt="cover_image">` | The cover image itself, by alt attribute (catches legacy variants) |
| `<div class="rich_media_thumb">` | Legacy cover container (older articles) |

**Script logic** (`remove_cover()` function — stack-based matcher for the containers):

```python
def remove_cover(html: str) -> tuple[str, int]:
    """Strip the cover image container. Returns (new_html, count_removed)."""
    count = 0
    for container_id in [
        'js_row_immersive_cover_img',
        'js_row_immersive_stream_wrap',
        'js_row_immersive_stream_mask'
    ]:
        html, n = strip_element_by_id(html, container_id)
        count += n
    # Also strip <img alt="cover_image">
    html, n = re.subn(r'<img[^>]*alt=["\']cover_image["\'][^>]*>', '', html)
    count += n
    # And legacy class-based container
    html, n = re.subn(r'<div class=["\']rich_media_thumb["\'][^>]*>.*?</div>',
                      '', html, flags=re.DOTALL)
    count += n
    return html, count
```

**Standalone usage** (for older files fetched before v1.2):

```bash
python scripts/remove_cover.py /path/to/article.html
# Idempotent — running it twice is a no-op
# Prints: "Removed 2 cover element(s)" + size delta + img count delta
```

**When NOT to remove the cover:** if the user wants the article archived exactly as it appeared in WeChat (legal/archival, or because the cover is informative). In that case, run `curl` manually and don't pass through the fetcher.

**CLI flag:** `--keep-cover` to skip the removal. (In v1.4+, the cover removal is part of the noise stripper flow — `--noise-level safe` keeps it on by default; using `--keep-cover` is a separate, simpler toggle.)

## Stack-Based Element Remover (used by all 3 fixes)

A naive regex like `<div id="X">.*?</div>` only matches up to the **first** `</div>` — so nested divs inside the container leave partial matches behind. The fix: walk forward counting `<div` vs `</div` until depth returns to zero.

```python
def strip_element_by_id(html: str, element_id: str) -> tuple[str, int]:
    """Remove <div id="X">...</div> handling arbitrary nesting.
    Returns (new_html, count_removed)."""
    pattern = re.compile(rf'<div[^>]*\bid=["\']{re.escape(element_id)}["\'][^>]*>')
    count = 0
    out = []
    pos = 0
    for m in pattern.finditer(html):
        out.append(html[pos:m.start()])
        # Find matching </div> via stack
        depth = 1
        i = m.end()
        while i < len(html) and depth > 0:
            open_match = re.search(r'<div[\s>]', html[i:])
            close_match = re.search(r'</div\s*>', html[i:])
            if not close_match:
                break
            if open_match and open_match.start() < close_match.start():
                depth += 1
                i += open_match.end()
            else:
                depth -= 1
                i += close_match.end()
        if depth == 0:
            count += 1
            pos = i
        else:
            # Unmatched — keep the opening tag as-is
            out.append(html[m.start():m.end()])
            pos = m.end()
    out.append(html[pos:])
    return ''.join(out), count
```

**Lesson:** applies to *any* tag pair with possible nesting — `<table>...</table>`, `<section>...</section>`, `<pre>...</pre>`, even `<a>...</a>`. When in doubt, use `BeautifulSoup` (`soup.find('div', id='X').decompose()`) — slower but correct.
