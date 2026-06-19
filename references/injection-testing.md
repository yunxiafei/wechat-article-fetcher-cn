# Injection-Test Pattern — Verify Stripper Rules

When a new noise-stripping rule doesn't seem to work, **don't trust visual inspection alone** — synthesize a test fixture by injecting the suspect element into a known-good HTML, run the stripper, verify with **structural regex** (not substring count).

## The Pattern (copy-pasteable)

```python
from pathlib import Path
import re, subprocess

# 1. Load a known-good article HTML
html = Path('/tmp/article.html').read_text(encoding='utf-8')

# 2. Inject a test fixture right before </body>
fixture = '<mp-future-component data-fake="1">test content</mp-future-component>'
html = html.replace('</body>', fixture + '</body')
Path('/tmp/test.html').write_text(html, encoding='utf-8')

# 3. Run the stripper
subprocess.run(['python', 'scripts/strip_noise.py', '/tmp/test.html', '--level', 'strict'], check=True)

# 4. Verify with PRECISE structural regex — NOT substring count
result = Path('/tmp/test.html').read_text(encoding='utf-8')
real_container = len(re.findall(r'<\s*mp-future-component[^>]*>', result))
content_marker = result.count('test content')
print(f'real containers remaining: {real_container}')  # expect 0
print(f'content still present: {content_marker}')      # expect 0
```

## Why Structural Regex, Not Substring Count

WeChat HTML contains 3 kinds of "remaining" text after a stripper runs, and naive `count()` checks conflate them:

1. **Real DOM elements** that should be gone
2. **JS string literals** that legitimately reference the element name, e.g. `document.getElementById('meta_content')` or `document.querySelector('mp-msg-cards')`
3. **Child element IDs** that share a prefix, e.g. `meta_content_hide_info` contains `meta_content`

`result.count('mp-future-component')` matches **all three**. A real `<mp-future-component>` element that's still in the file is one occurrence; a JS string literal referencing it is another. You can't tell them apart with substring count.

**The structural regex** `r'<\s*mp-future-component[^>]*>'` matches **only real opening tags** — it requires the `<` prefix and a `>` (or self-closing `/>`) suffix. JS string literals and child ID references don't match.

## Test Fixture Templates (4 H5 Forms)

When testing H5 web-component strippers, use these 4 fixture forms:

```python
# Form 1: paired mp-xxx tag with shadow children (lazy match needed)
fixture_1 = """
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
fixture_2 = """
<mp-related-articles related-article-tpl="" related-article-data="{}" class="related-articles"/>
"""

# Form 3: div wrapper with classic HTML
fixture_3 = """
<div class="msg_cards_wrp">
  <div class="msg_cards">
    <a class="msg_card">
      <span class="msg_card_title">喜欢此内容的人还喜欢 1</span>
    </a>
  </div>
</div>
"""

# Form 4: multi-line attribute (lazy match across newlines needed)
fixture_4 = """
<mp-article-by-categories
    class="article_by_categories"
    related-article-tpl=""
    related-article-data="{}"
>
  <div slot="card">测试</div>
</mp-article-by-categories>
"""

# Inject all 4 at once
fixtures = fixture_1 + fixture_2 + fixture_3 + fixture_4
html = html.replace('</body>', fixtures + '</body')
```

**After running strict stripper, verify all 4:**

```python
result = Path('/tmp/test.html').read_text(encoding='utf-8')

# Structural grep — real DOM containers (all should be 0)
assert len(re.findall(r'<\s*mp-msg-cards[^>]*>', result)) == 0
assert len(re.findall(r'<\s*mp-related-articles[^>]*>', result)) == 0
assert len(re.findall(r'<\s*mp-article-by-categories[^>]*>', result)) == 0
assert len(re.findall(r'<\s*div[^>]*\bclass="msg_cards"', result)) == 0

# Substring count for content markers (all should be 0)
assert result.count('测试文章 1') == 0
assert result.count('喜欢此内容的人还喜欢') == 0
```

**Why `[\s\S]*?` not `.*?`:** the inner `related-article-data="{}"` attribute may have a serialized JSON payload spanning newlines. `.*?` won't match across newlines without `re.DOTALL`, but using `[\s\S]*?` is robust whether or not DOTALL is set. (The stripper passes `re.DOTALL` already, so the choice is defensive.)

## Why Paired AND Self-Closing

WeChat emits the self-closing form when the data is fully in attributes (no shadow children), and the paired form when there are nested `mp-` children. **Both appear in the wild.** Strip both.

Example:
- `<mp-msg-cards data-source="30" data-shuffle="1">...</mp-msg-cards>` (paired, has children)
- `<mp-related-articles related-article-data="{}"/>` (self-closing, data in attributes)

## Pitfall: The `id`-only vs `class`-only Distinction

When a noise element has both an `id` and a `class`, your rule needs to handle both — the WeChat HTML may use either depending on the article's publish date:

```python
# Both of these should be stripped by the same rule:
# <div id="meta_content" class="meta_content">...</div>
# <div class="meta_content">...</div>
# <div id="meta_content">...</div>
```

The `NOISE_RULES` table in `noise-stripper.md` lists **both** forms for most rules. If you add a new rule with only an `id` selector, you'll miss the `class`-only variants (and vice versa).

## Common Test Failure Modes

**1. Rule claims to strip "2" but visual inspection shows elements remain**

The rule is matching the wrong thing — likely a JS string literal or child ID. Verify with structural regex.

**2. Rule claims to strip "0" but you know the element is there**

The selector doesn't match. Check whether the element uses `id` or `class` (or both). Check whether the attribute order is `id="X" class="Y"` vs `class="Y" id="X"` (regex should be order-independent with `[^>]*`).

**3. Rule strips 1 form but not the other (paired vs self-closing)**

You only added one form to the rule list. Add both. See `mp-msg-cards` and `mp-related-articles` in `NOISE_RULES['strict']` for the canonical example.

**4. Rule strips the container but leaves nested content**

You're using non-greedy `.*?` over `<div>...</div>` with nested divs. Switch to the stack-based matcher in `css-fixes.md` §"Stack-Based Element Remover".

**5. Strip count is N+1 where N is the real count**

There's a JS string literal or comment referencing the element. Use structural regex to confirm; the count is misleading.

## A Complete Reusable Test Harness

```python
#!/usr/bin/env python3
"""Test a new noise stripper rule by injecting fixtures into a known-good article."""
import re, subprocess, sys
from pathlib import Path

def test_rule(rule_selector: str, rule_kind: str, level: str, fixture: str) -> bool:
    """Test that a stripper rule removes an injected fixture."""
    # Setup
    src = Path('/tmp/known_good_article.html')
    if not src.exists():
        print(f"⚠️  {src} not found — copy any fetched article here first")
        return False
    test_path = Path('/tmp/test_inject.html')
    html = src.read_text(encoding='utf-8')
    html = html.replace('</body>', fixture + '</body>')
    test_path.write_text(html, encoding='utf-8')

    # Run stripper
    subprocess.run(['python', 'scripts/strip_noise.py', str(test_path), '--level', level], check=True)

    # Verify
    result = test_path.read_text(encoding='utf-8')
    # Structural regex for the specific element form
    if rule_kind == 'id':
        pattern = rf'<\s*div[^>]*\bid=["\']{re.escape(rule_selector)}["\']'
    elif rule_kind == 'class':
        pattern = rf'<\s*div[^>]*\bclass=["\'][^"\']*\b{re.escape(rule_selector)}\b'
    elif rule_kind == 'h5_paired':
        pattern = rf'<\s*{re.escape(rule_selector)}[^>]*>'
    elif rule_kind == 'h5_self':
        pattern = rf'<\s*{re.escape(rule_selector)}[^>]*/>'
    else:
        raise ValueError(f"Unknown rule_kind: {rule_kind}")

    real_remaining = len(re.findall(pattern, result))
    status = "✅" if real_remaining == 0 else "❌"
    print(f"{status} {rule_selector} (level={level}): {real_remaining} real elements remaining")
    return real_remaining == 0

# Example usage:
# test_rule('js_future_widget', 'id', 'safe', '<div id="js_future_widget">test</div>')
# test_rule('mp-future-component', 'h5_paired', 'strict', '<mp-future-component>test</mp-future-component>')
```

**Run as part of CI for any new rule:** if the test harness reports `❌`, the rule doesn't actually strip what it claims to.
