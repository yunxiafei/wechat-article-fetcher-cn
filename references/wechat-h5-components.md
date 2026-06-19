# WeChat H5 Web Components — Patterns & Stripper Reference

WeChat renders many post-article UI blocks as **custom web components** (not regular HTML). They're always `mp-` prefixed. The current v1.4 stripper handles 3 of them; this file documents the full known set plus the test injection patterns.

## Known H5 components in WeChat articles (as of 2026-06-19)

| Component | Class wrapper | What it shows | When it appears |
|-----------|---------------|---------------|-----------------|
| `<mp-msg-cards>` | `msg_cards` | "喜欢此内容的人还喜欢" (people who liked this also liked) — 3 small article previews | Almost all articles |
| `<mp-related-articles>` | `related_articles` | "相关阅读" — 2-5 long-form article cards | Popular articles only |
| `<mp-article-by-categories>` | (none) | "分类推荐" — category-grouped article list | Brand-account articles |
| `<mp-common-product>` | `product_card` | Product ad cards from Tencent ad network | Articles with monetization enabled |
| `<mp-common-videosnap>` | `video_snap` | Embedded video preview | Articles with video embeds (NOT a noise element — preserve) |
| `<mp-style-type>` | (none) | Style preset indicator | Always present, but inert — doesn't render visible content |

The first three are **noise** in the strict-stripper sense. `<mp-common-videosnap>` is **content** — never strip it. `<mp-style-type>` is harmless but you can ignore it (no visible output).

## How the H5 web components work under the hood

These are **shadow-DOM web components**. The `<mp-msg-cards>` element looks like a single tag in the source HTML, but when the browser parses it, it expands into a full DOM tree inside its shadow root. The element's *attributes* carry the data (often as a JSON-encoded string in `data-source` or a similar attribute).

**Implication for stripping:** the actual content of the card is *not* in the source HTML — it's rendered by JS at page load. So the only thing the stripper needs to remove is the `<mp-msg-cards>` tag itself (and any sibling `msg_cards` div wrapper). You don't need to recurse into the JSON payload in the attributes.

Example source (the kind of structure you'll see in WeChat HTML):

```html
<!-- Inline data attribute (rare) -->
<mp-msg-cards
  data-source="30"
  data-shuffle="1"
  data-from="related_article"
  data-tag="recmd"
  cards="[{\"title\":\"...\", \"desc\":\"...\"}, ...]"
>
  <!-- Shadow DOM content (rendered by JS, NOT in source) -->
</mp-msg-cards>

<!-- Or with sibling div wrapper (common) -->
<div class="msg_cards_wrp">
  <div class="msg_cards">
    <a class="msg_card" href="...">
      <span class="msg_card_title">推荐文章标题</span>
    </a>
    ...
  </div>
</div>
```

## Test injection patterns

When you need to verify a stripper rule, inject fixtures directly into a known-good article HTML right before `</body>`. v1.4 ships 4 patterns — one per form:

```python
# Form 1: paired mp-xxx tag with shadow children (lazy match needed)
test_cards = """
<mp-msg-cards data-tag="recmd" data-source="30">
  <mp-msg-card>
    <mp-msg-card__title>测试文章 1：标题 1</mp-msg-card__title>
  </mp-msg-card>
  <mp-msg-card>
    <mp-msg-card__title>测试文章 2：标题 2</mp-msg-card__title>
  </mp-msg-card>
</mp-msg-cards>
"""

# Form 2: self-closing mp-xxx (JSON in attribute, no body)
test_cards += """
<mp-related-articles related-article-tpl="" related-article-data="{}" class="related-articles"/>
"""

# Form 3: div wrapper with classic HTML
test_cards += """
<div class="msg_cards_wrp">
  <div class="msg_cards">
    <a class="msg_card">
      <span class="msg_card_title">喜欢此内容的人还喜欢 1</span>
    </a>
  </div>
</div>
"""

# Form 4: multi-line attribute (lazy match across newlines needed)
test_cards += """
<mp-article-by-categories
    class="article_by_categories"
    related-article-tpl=""
    related-article-data="{}"
>
  <div slot="card">测试</div>
</mp-article-by-categories>
"""
```

After running the strict stripper, verify with **structural regexes** (see SKILL.md "Injection-Test Debugging Pattern"):

```python
# Structural grep — real DOM containers
len(re.findall(r'<\s*mp-msg-cards', html))              # expect 0
len(re.findall(r'<\s*mp-related-articles', html))       # expect 0
# Substring count for content markers
html.count('测试文章 1')                                  # expect 0
html.count('喜欢此内容的人还喜欢')                         # expect 0
```

## Adding a new H5 rule (recipe)

When WeChat ships a new recommendation block, the recipe to add a stripper rule is:

1. Open the article in Chrome DevTools → Elements → find the new custom element (always `mp-` prefixed)
2. Check whether it has a div wrapper class (e.g. `msg_cards` for `<mp-msg-cards>`) — if so, the class wrapper is a useful fallback rule
3. Add paired and self-closing patterns to `class_rules['strict']` in `fetch_wechat.py` AND to the same section in `strip_noise.py` (both files duplicate the rules — keep them in sync)
4. Add the test fixture to your injection test
5. Verify with structural regex, not substring count

**Why the `[\s\S]*?` and not `.*?`:** the inner `related-article-data="{}"` attribute may have a serialized JSON payload spanning newlines. `.*?` won't match across newlines without `re.DOTALL`, but using `[\s\S]*?` is robust whether or not DOTALL is set. (The stripper passes `re.DOTALL` already, so the choice is defensive.)

**Why paired and self-closing both:** WeChat emits the self-closing form when the data is fully in attributes (no shadow children), and the paired form when there are nested `mp-` children. Both appear in the wild. Strip both.

## Edge case: when "noise" is actually content

`<mp-common-videosnap>` is technically a web component but **it's a video embed, not a recommendation block**. Stripping it would destroy actual article content. The current stripper does NOT have a rule for it. If you add new H5 component rules, always check whether the element is a **content element** (videos, polls, mini-program cards) vs a **navigation/recommendation element** before stripping.

Rule of thumb: if the custom element name contains `product`, `card`, `snap`, `weapp`, `miniprogram` — check carefully. If it contains `related`, `recommend`, `recmd`, `tags`, `categories`, `author` — it's noise.

## Empirical notes from v1.4 testing

- The `mp-msg-cards` form is **3-5x more common** than the div-wrapper `msg_cards` form. Either will appear depending on the article's publish date (newer = web component, older = div wrapper).
- Some articles have **both** `<mp-msg-cards>` AND a separate `msg_cards` div for "延伸阅读" (extended reading) — they're different content, but both should be stripped in strict mode.
- `<mp-related-articles>` with non-empty data is rare (~5% of articles in the 2026-06-19 IMA KB sample). Most articles with it are 100k+ reads.

## Related

- SKILL.md §"H5 Web-Component Rules (v1.4+, strict level)" — the user-facing summary
- SKILL.md §"The Injection-Test Debugging Pattern" — how to verify rules
- SKILL.md §"Pitfall 11" — why nested divs require a stack matcher
- `references/wechat-discovery.md` — why we can't get these URLs from external search
