#!/usr/bin/env python3
"""智能剔除微信文章中的无关元素 — 分档可调。

档位（从最保守到最激进）：
  - safe    🟢  删除封面/底部工具栏/PC 二维码/广告容器 — 几乎不会影响阅读
  - normal  🟡  + 元信息区/作者卡片/关注引导 — 适合离线归档
  - strict  🔴  + 原创标/分享按钮/相关推荐 — 只要纯正文

默认档：safe。命令行可用 --level 切换。

用法：
  python strip_noise.py <html_file>                  # 默认 safe
  python strip_noise.py <html_file> --level normal  # 较激进
  python strip_noise.py <html_file> --level strict  # 只留正文
  python strip_noise.py <html_file> --list          # 列出所有档位的元素
"""
import argparse
import re
import sys
from pathlib import Path

# 三档规则
LEVELS = {
    'safe': {
        'immersive_cover':           r'<div[^>]*id="js_row_immersive_cover_img"[^>]*>.*?</div>\s*',
        'immersive_stream_wrap':     r'<div[^>]*id="js_row_immersive_stream_wrap"[^>]*>.*?</div>\s*</div>\s*',
        'immersive_stream_mask':     r'<div[^>]*id="js_row_immersive_stream_mask"[^>]*>.*?</div>\s*',
        'cover_image':               r'<img[^>]*alt="cover_image"[^>]*>\s*',
        'rich_media_thumb':          r'<div[^>]*class="[^"]*rich_media_thumb[^"]*"[^>]*>.*?</div>\s*',
        'bottom_bar':                r'<div[^>]*id="js_article_bottom_bar"[^>]*>.*?</div>\s*',
        'pc_qr_code':                r'<div[^>]*id="js_pc_qr_code"[^>]*>.*?</div>\s*',
        'qr_code':                   r'<div[^>]*class="[^"]*qr_code[^"]*"[^>]*>.*?</div>\s*',
        'advertise':                 r'<div[^>]*class="[^"]*advertise[^"]*"[^>]*>.*?</div>\s*',
        'ad_container':              r'<div[^>]*class="[^"]*ad-container[^"]*"[^>]*>.*?</div>\s*',
        'reward_alert':              r'<div[^>]*id="js_reward_alert"[^>]*>.*?</div>\s*',
        'js_loading':                r'<div[^>]*id="js_loading"[^>]*>.*?</div>\s*',
        'js_adtipp':                 r'<div[^>]*id="js_adtipp"[^>]*>.*?</div>\s*',
    },
    'normal': {
        'meta_content':              r'<div[^>]*id="meta_content"[^>]*>.*?</div>\s*',
        'profile_card':              r'<div[^>]*id="js_profile_card"[^>]*>.*?</div>\s*',
        'novel_card':                r'<div[^>]*id="js_novel_card"[^>]*>.*?</div>\s*',
        'js_appmsg_author':          r'<div[^>]*class="[^"]*appmsg_author[^"]*"[^>]*>.*?</div>\s*',
        'share_notice':              r'<div[^>]*id="js_share_notice"[^>]*>.*?</div>\s*',
        'tags':                      r'<div[^>]*id="js_tags"[^>]*>.*?</div>\s*',
    },
    'strict': {
        'copyright_logo':            r'<span[^>]*id="copyright_logo"[^>]*>.*?</span>\s*',
        'related_area':              r'<div[^>]*id="js_related_area"[^>]*>.*?</div>\s*',
        'comment_area':              r'<div[^>]*id="js_comment_area"[^>]*>.*?</div>\s*',
        'history':                   r'<div[^>]*id="js_history"[^>]*>.*?</div>\s*',
        'appmsg_card':               r'<div[^>]*class="[^"]*appmsg_card[^"]*"[^>]*>.*?</div>\s*',
        'related_pic':               r'<div[^>]*class="[^"]*related_pic[^"]*"[^>]*>.*?</div>\s*',
        # H5 推荐卡片（喜欢此内容的人还喜欢）— 用最短匹配 + 删除到下一个 mp 元素
        'mp_msg_cards':              r'<mp-msg-cards[^>]*>[\s\S]*?</mp-msg-cards>',
        'mp_msg_cards_self':         r'<mp-msg-cards[^>]*/>',
        'mp_related_articles':       r'<mp-related-articles[^>]*>[\s\S]*?</mp-related-articles>',
        'mp_related_articles_self':  r'<mp-related-articles[^>]*/>',
        'mp_article_by_cats':        r'<mp-article-by-categories[^>]*>[\s\S]*?</mp-article-by-categories>',
        'mp_article_by_cats_self':   r'<mp-article-by-categories[^>]*/>',
        'msg_cards':                 r'<div[^>]*class="[^"]*msg_cards[^"]*"[^>]*>[\s\S]*?</div>\s*',
        'related_articles_div':      r'<div[^>]*class="[^"]*related_articles[^"]*"[^>]*>[\s\S]*?</div>\s*',
    },
}

LEVEL_DESCRIPTIONS = {
    'safe':   '🟢 安全：删 cover/底部/广告/二维码 — 不影响阅读',
    'normal': '🟡 较激进：+ 元信息/作者卡/小说卡/分享提示',
    'strict': '🔴 只留正文：+ 原创标/相关推荐/评论区/历史',
}


def strip(html: str, level: str = 'safe') -> tuple[str, dict]:
    """Strip noise elements. Returns (new_html, removed_dict)."""
    if level not in LEVELS:
        raise ValueError(f"Unknown level: {level}. Use 'safe', 'normal', or 'strict'.")
    removed = {}
    for rule_name, pattern in LEVELS[level].items():
        new_html, n = re.subn(pattern, '', html, flags=re.DOTALL)
        if n > 0:
            html = new_html
            removed[rule_name] = n
    return html, removed


def main():
    ap = argparse.ArgumentParser(description='智能剔除微信文章无关元素')
    ap.add_argument('html_file', nargs='?', help='HTML 文件路径')
    ap.add_argument('--level', default='safe', choices=list(LEVELS.keys()),
                    help='剔除档位: safe（默认）/ normal / strict')
    ap.add_argument('--list', action='store_true', help='列出所有档位及对应元素')
    args = ap.parse_args()

    if args.list:
        print('=== 档位与对应元素 ===\n')
        for lvl, rules in LEVELS.items():
            print(f'{LEVEL_DESCRIPTIONS[lvl]}')
            for r in rules:
                print(f'   • {r}')
            print()
        return

    p = Path(args.html_file)
    if not p.exists():
        sys.exit(f'❌ 文件不存在: {p}')

    html = p.read_text(encoding='utf-8')
    before_size = len(html)
    img_pat = re.compile(r'<img\s')
    before_imgs = len(img_pat.findall(html))

    new_html, removed = strip(html, args.level)
    after_size = len(new_html)
    after_imgs = len(img_pat.findall(new_html))

    p.write_text(new_html, encoding='utf-8')

    print(f'✅ 档位: {args.level}  {LEVEL_DESCRIPTIONS[args.level]}')
    print(f'   文件: {p}')
    print(f'   大小: {before_size//1024} KB → {after_size//1024} KB (省 {(before_size-after_size)//1024} KB)')
    print(f'   图片: {before_imgs} → {after_imgs}')
    print(f'   剔除 {len(removed)} 类共 {sum(removed.values())} 个元素:')
    for k, n in sorted(removed.items(), key=lambda x: -x[1]):
        print(f'     • {k}: {n}×')


if __name__ == '__main__':
    main()
