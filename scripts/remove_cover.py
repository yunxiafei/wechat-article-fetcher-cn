#!/usr/bin/env python3
"""剔除微信文章封面 — 适用于 WeChat-article-fetcher skill。

删除的元素：
1. <div id="js_row_immersive_cover_img"> — 沉浸式封面
2. <img alt="cover_image"> — 任何 alt="cover_image" 的图片
3. <div id="js_row_immersive_stream_wrap"> — 整个沉浸式流容器
4. <div id="js_row_immersive_stream_mask"> — 沉浸式遮罩

幂等：反复运行不会出问题。
"""
import sys, re
from pathlib import Path

def remove_cover(html: str) -> tuple[str, int]:
    """删除封面元素，返回 (new_html, removed_count)."""
    removed = 0
    patterns = [
        # 沉浸式封面（最近常见形式）
        r'<div[^>]*id="js_row_immersive_cover_img"[^>]*>.*?</div>\s*',
        # 整个沉浸式流容器
        r'<div[^>]*id="js_row_immersive_stream_wrap"[^>]*>.*?</div>\s*</div>\s*',
        # 沉浸式遮罩
        r'<div[^>]*id="js_row_immersive_stream_mask"[^>]*>.*?</div>\s*',
        # 任何 alt="cover_image" 的 img 标签
        r'<img[^>]*alt="cover_image"[^>]*>\s*',
        # 老式封面：var cover / msg_cover
        r'<div[^>]*class="[^"]*rich_media_thumb[^"]*"[^>]*>.*?</div>\s*',
    ]
    for pat in patterns:
        new_html, n = re.subn(pat, '', html, flags=re.DOTALL)
        if n > 0:
            html = new_html
            removed += n
    return html, removed


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python remove_cover.py <html_file>")
        sys.exit(1)
    p = Path(sys.argv[1])
    html = p.read_text(encoding='utf-8')
    new_html, n = remove_cover(html)
    if n == 0:
        print(f"⚠️  No cover found in {p}")
    else:
        p.write_text(new_html, encoding='utf-8')
        before_kb = len(html) // 1024
        after_kb = len(new_html) // 1024
        img_pat = re.compile(r'<img\s')
        before_imgs = len(img_pat.findall(html))
        after_imgs = len(img_pat.findall(new_html))
        print(f"✅ Removed {n} cover element(s) from {p}")
        print(f"   size: {before_kb} KB → {after_kb} KB")
        print(f"   imgs: {before_imgs} → {after_imgs}")
