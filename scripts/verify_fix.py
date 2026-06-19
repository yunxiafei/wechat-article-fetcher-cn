#!/usr/bin/env python3
"""Verify that a fetched WeChat HTML has the visibility fix applied correctly.

Usage:
    python verify_fix.py path/to/article.html
    python verify_fix.py ./archive/  # verify all .html in dir
"""
import argparse
import re
import sys
from pathlib import Path


def verify(html: str) -> dict:
    """Check the CSS fix and report stats. Recognizes BOTH fix marker styles:

    - Modern (skill v1.0+): `<style id="wechat-fetch-fix">`
    - Legacy (pre-skill): inline `visibility: visible !important` without id
    """
    body_text = re.sub(r'<[^>]+>', '', html)
    body_len = len(body_text.strip())
    has_modern_marker = 'wechat-fetch-fix' in html
    has_legacy_override = 'visibility: visible !important' in html
    has_original_hidden = 'visibility: hidden' in html  # should still be present
    has_override = has_modern_marker or has_legacy_override
    img_count = len(re.findall(r'<img\s', html))
    has_data_src = 'data-src=' in html
    return {
        'size_kb': len(html) // 1024,
        'body_text_len': body_len,
        'has_modern_marker': has_modern_marker,
        'has_legacy_override': has_legacy_override,
        'has_original_hidden_css': has_original_hidden,
        'has_any_override': has_override,
        'img_count': img_count,
        'has_data_src_attrs': has_data_src,
    }


def assess(v: dict) -> tuple[str, str]:
    """Return (status, message) — PASS / WARN / FAIL."""
    if not v['has_any_override']:
        return 'FAIL', "no visibility override found — fix not applied"
    if v['body_text_len'] < 200:
        return 'WARN', f"body text only {v['body_text_len']} chars (expected 300+)"
    if v['has_data_src_attrs']:
        return 'WARN', f"{v['img_count']} images have data-src (lazy load may not work)"
    if v['has_legacy_override'] and not v['has_modern_marker']:
        # Works but uses old format — recommend re-patching
        marker = 'legacy'
    else:
        marker = 'modern'
    return 'PASS', f"body {v['body_text_len']} chars, {v['img_count']} imgs, {v['size_kb']} KB ({marker})"


def main():
    p = argparse.ArgumentParser(description="Verify WeChat HTML fix.")
    p.add_argument('path', help='HTML file or directory')
    args = p.parse_args()

    path = Path(args.path)
    if path.is_dir():
        files = sorted(path.glob('*.html'))
    elif path.is_file():
        files = [path]
    else:
        sys.exit(f"❌ Not found: {path}")

    if not files:
        sys.exit(f"❌ No HTML files in {path}")

    pass_n = warn_n = fail_n = 0
    for f in files:
        html = f.read_text(errors='ignore')
        v = verify(html)
        status, msg = assess(v)
        icon = {'PASS': '✅', 'WARN': '⚠️ ', 'FAIL': '❌'}[status]
        print(f"{icon} {status:4s} {f.name[:60]:<60s} {msg}")
        if status == 'PASS': pass_n += 1
        elif status == 'WARN': warn_n += 1
        else: fail_n += 1

    print(f"\n=== {len(files)} files: {pass_n} PASS, {warn_n} WARN, {fail_n} FAIL ===")
    sys.exit(0 if fail_n == 0 else 1)


if __name__ == '__main__':
    main()
