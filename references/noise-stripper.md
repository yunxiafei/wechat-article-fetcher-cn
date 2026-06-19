# Noise Stripper — 3 Levels, 11 Rules, Stack Matcher

The noise stripper removes WeChat's chrome (toolbar, ads, comments, related articles) so the offline HTML reads like a clean article. Three cumulative levels: `safe` < `normal` < `strict`.

## Quick Reference

| Level | Strips (additionally) | What you keep |
|-------|----------------------|---------------|
| 🟢 `safe` (default) | bottom toolbar, PC QR, `qr_code` divs, ad containers, reward alert, loading spinner, adtipp | title, author, date, body, all images |
| 🟡 `normal` | + meta_content, author card, novel card, share notice, tags | title, body, all images |
| 🔴 `strict` | + original-tag span, related-articles, comments, history, appmsg_card, related_pic, `<mp-*>` H5 web components | body + images only — nothing else |

**Levels are cumulative:** `strict` = `safe` + `normal` + `strict` rules. CLI:

```bash
python scripts/fetch_wechat.py --url "..." --out ./article.html --noise-level strict
```

## The Rule Table (12 rules, 3 groups)

### 🟢 Safe (always on, default)

| Rule | Selector / pattern | What it is |
|------|--------------------|------------|
| `bottom_toolbar` | `id="js_bottombar"` or `class="rich_media_tool"` | Share / like / comment toolbar at the bottom |
| `pc_qr_code` | `class="pc_qr_code"` or `id="js_pc_qr_code"` | "Scan to read on phone" QR |
| `qr_code` | `class="qr_code"` (any) | Generic QR code blocks |
| `ad_container` | `class*="ad_"` or `id*="ad-"` | Ad slots, brand promos |
| `reward_alert` | `id="js_reward_alert"` | "赞赏" (tip) prompt |
| `loading_spinner` | `id="loading"` or `class="loading-spinner"` | Page-load spinner |
| `adtipp` | `class="adtipp"` or `id="js_adtipp"` | Ad tip |

### 🟡 Normal (added when `--noise-level normal`)

| Rule | Selector / pattern | What it is |
|------|--------------------|------------|
| `meta_content` | `id="meta_content"` (full container, stack-matched) | Author + date + read-count strip at the top |
| `author_card` | `class="author_card"` or `id="js_author_card"` | "About the author" box |
| `novel_card` | `class="novel_card"` | "本内容为小说" promo |
| `share_notice` | `id="js_share_notice"` | "分享到朋友圈" popup |
| `tag_list` | `class="tag_list"` or `class="article-tag"` | Tag chips at the bottom |

### 🔴 Strict (added when `--noise-level strict`)

| Rule | Selector / pattern | What it is |
|------|--------------------|------------|
| `original_tag` | `class="original_tag"` or `id="js_original_tag"` | "原创" badge |
| `related_articles` | `id="js_related_articles"` or `class="related_articles"` | "相关阅读" block |
| `comment_area` | `id="js_comment_area"` or `class="comment_area"` | Comment section |
| `history` | `id="history"` | "阅读历史" (only on re-visit) |
| `appmsg_card` | `class="appmsg_card"` | Generic message card |
| `related_pic` | `class="related_pic"` | Related image grid |
| `mp_h5_components` | `<mp-msg-cards>`, `<mp-related-articles>`, `<mp-article-by-categories>` (paired + self-closing) | H5 web-component recommendation blocks — see [`wechat-h5-components.md`](wechat-h5-components.md) for full catalog |

## Standalone Usage (for older files or fine-tuning)

```bash
python scripts/strip_noise.py /path/to/article.html                    # safe (default)
python scripts/strip_noise.py /path/to/article.html --level normal     # safe + normal
python scripts/strip_noise.py /path/to/article.html --level strict     # all 3 groups
python scripts/strip_noise.py --list                                   # show what each level does
```

**Idempotent** — re-running on an already-stripped file is a no-op (zero elements removed).

## The Implementation Pattern

Each rule maps to a selector → strip function. Most use the **stack-based matcher** for nested divs (see `css-fixes.md` §"Stack-Based Element Remover" for the helper). Rules that operate on attributes only (e.g. `<img alt="cover_image">`) use plain regex.

```python
NOISE_RULES = {
    'safe': [
        ('id', 'js_bottombar', 'bottom_toolbar'),
        ('class', 'pc_qr_code', 'pc_qr_code'),
        ('class', 'qr_code', 'qr_code'),
        ('class_contains', 'ad_', 'ad_container'),
        ('id', 'js_reward_alert', 'reward_alert'),
        ('id', 'loading', 'loading_spinner'),
        ('class', 'adtipp', 'adtipp'),
    ],
    'normal': [
        ('id', 'meta_content', 'meta_content'),
        ('class', 'author_card', 'author_card'),
        ('id', 'js_author_card', 'author_card'),
        ('class', 'novel_card', 'novel_card'),
        ('id', 'js_share_notice', 'share_notice'),
        ('class', 'tag_list', 'tag_list'),
        ('class', 'article-tag', 'tag_list'),
    ],
    'strict': [
        ('class', 'original_tag', 'original_tag'),
        ('id', 'js_related_articles', 'related_articles'),
        ('class', 'related_articles', 'related_articles'),
        ('id', 'js_comment_area', 'comment_area'),
        ('class', 'comment_area', 'comment_area'),
        ('id', 'history', 'history'),
        ('class', 'appmsg_card', 'appmsg_card'),
        ('class', 'related_pic', 'related_pic'),
        # H5 web components (paired + self-closing) — separate regex pass
        ('h5_paired', r'<mp-msg-cards[^>]*>[\s\S]*?</mp-msg-cards>', 'mp_msg_cards'),
        ('h5_self', r'<mp-related-articles[^>]*/>', 'mp_related_articles'),
        ('h5_paired', r'<mp-article-by-categories[^>]*>[\s\S]*?</mp-article-by-categories>', 'mp_article_by_categories'),
    ],
}

def strip_noise(html: str, level: str = 'safe') -> tuple[str, list[str]]:
    """Strip noise elements by level. Returns (new_html, list_of_stripped_names)."""
    levels_to_apply = ['safe']
    if level in ('normal', 'strict'):
        levels_to_apply.append('normal')
    if level == 'strict':
        levels_to_apply.append('strict')

    stripped = []
    for lvl in levels_to_apply:
        for rule in NOISE_RULES[lvl]:
            kind, target, name = rule
            if kind in ('id', 'class', 'class_contains'):
                html, n = strip_element_by_selector(html, kind, target)
            elif kind == 'h5_paired':
                html, n = re.subn(target, '', html, flags=re.DOTALL)
            elif kind == 'h5_self':
                html, n = re.subn(target, '', html)
            else:
                raise ValueError(f"Unknown rule kind: {kind}")
            if n > 0:
                stripped.append(f"{name} ({n})")
    return html, stripped
```

**For `class_contains` rules** (e.g. `ad_` matches `ad_container`, `ad_banner`, etc.), the matcher uses regex on the class attribute and applies the same stack-based depth tracker.

## The Nested-Div Trap (Pitfall #8)

A naive regex like `<div id="X">.*?</div>` (non-greedy) only matches up to the **first** `</div>`, so if the container has any nested divs inside it, the regex leaves the rest behind.

**Real example we hit:** the `meta_content` container has a nested `<div class="rich_media_meta_list">` inside. A non-greedy regex matched up to that inner `</div>`, leaving the rest of the meta_content div behind — including the closing tag. The file ended up with **3 occurrences** of `meta_content`: 1 partial real div + 2 JS string literals like `document.getElementById('meta_content')`.

**The fix:** the stack-based matcher in `css-fixes.md`. It walks forward counting `<div` vs `</div` until depth returns to zero, so nested divs are handled correctly.

**Generalization:** applies to *any* tag pair with possible nesting — `<table>...</table>`, `<section>...</section>`, `<pre>...</pre>`, even `<a>...</a>` if nested links exist. When in doubt, use `BeautifulSoup` (`soup.find('div', id='X').decompose()`) — slower but correct.

## Why "safe" is the default

`safe` removes only the most universally-undesirable chrome (toolbar, QR codes, ads, reward prompts, loading spinner) while keeping all article metadata (author, date, read count) and content.

Use `normal` when the user is archiving for personal reading — strips the noisy author card and share notices that add nothing to the content.

Use `strict` when the user wants the article as a clean text + image dump — strips everything including comments, related articles, H5 recommendation blocks. **Warning:** `<mp-common-videosnap>` is technically a web component but it's a video embed (content, not noise) — **never** add a generic `mp-*` strip rule without checking first. See [`wechat-h5-components.md`](wechat-h5-components.md) §"Edge case: when 'noise' is actually content".

## Adding a New Rule

1. **Identify the selector** — open the article in Chrome DevTools, find the noise element, note its `id` or `class`
2. **Pick the level** — is this universally-undesirable (safe), metadata chrome (normal), or content-adjacent (strict)?
3. **Add to `NOISE_RULES`** in both `fetch_wechat.py` and `strip_noise.py` (keep them in sync)
4. **Test with the injection pattern** — see [`injection-testing.md`](injection-testing.md)
5. **Verify with structural regex** — `len(re.findall(r'<\s*div[^>]*\bid="X"', html))` should be 0 after stripping

**Rule of thumb for H5 components:** if the custom element name contains `product`, `card`, `snap`, `weapp`, `miniprogram` — check carefully (might be content). If it contains `related`, `recommend`, `recmd`, `tags`, `categories`, `author` — it's noise.
