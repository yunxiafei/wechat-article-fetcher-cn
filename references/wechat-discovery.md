# WeChat Article Discovery: Beyond IMA

When you need a WeChat article's URL but **don't have it** (e.g. IMA stored it as `(no url)`, or you're starting from a title only), where do you look? **This file is the empirical map.**

## TL;DR

**No public search engine systematically indexes WeChat articles.** Sogou is the only one with permission, and it triggers aggressive anti-scraping after a handful of calls. Plan accordingly.

## Search engine coverage matrix (tested 2026-06-19)

Test query: `OpenClaw 自我研究 site:mp.weixin.qq.com`

| Engine | URL | Returns mp.weixin links? | Anti-scraping? |
|--------|-----|------------------------|----------------|
| **Sogou (搜狗)** | `weixin.sogou.com/weixin?type=2&query=...` | ✅ Yes (3 results on test query) | ⚠️ **Hard** — `/antispider/` after 1-2 calls, `Set-Cookie: black_passportid=1` |
| **Soso (搜搜)** | `soso.com/q?query=...` | ❌ Redirects to Sogou (merged 2014) | Same as Sogou |
| **Bing CN** | `cn.bing.com/search?q=...+site:mp.weixin.qq.com` | ❌ 0 results | Mild (Cloudflare) |
| **Baidu** | `baidu.com/s?wd=...+site:mp.weixin.qq.com` | ❌ 1.5 KB response | ⚠️ **Hard** — captcha wall, ~zero content |
| **360 Search** | `so.com/s?q=...+site:mp.weixin.qq.com` | ❌ 0 mp.weixin hits | Mild |
| **Toutiao Search** | `so.toutiao.com/search?keyword=...` | ❌ 0 hits (Toutiao doesn't index WeChat) | None |
| **Google** | `google.com/search?q=...+site:mp.weixin.qq.com` | ❌ 0 hits (Google blocked in mainland, also no index) | n/a |
| **WeChat Open Platform** | `developers.weixin.qq.com/search?query=...` | ❌ 0 hits (dev docs only) | None |

**Conclusion:** Sogou is the only viable public source, and it actively fights automation.

## Sogou anti-scraping mechanism (the deep dive)

When you `curl` a Sogou `/link?url=...` jump URL, here's what happens:

```
HTTP/1.1 302 Found
Server: nginx
Location: http://weixin.sogou.com/antispider/?from=%2Flink%3Furl%3D...
Set-Cookie: black_passportid=1; domain=.sogou.com; ...
x_log_ext: ret=0&ret_exp=0&user_level=136
```

**What triggers it:**
- 1-2 jump URL requests from a "browser" with default curl UA
- High request rate from one IP
- Missing/normal browser headers

**The cookie `black_passportid=1`** is the kill-switch — once set, Sogou returns the antispider page for **all subsequent requests from that IP** for ~hours to a day.

**Headers that help (but don't fully prevent):**
- Real desktop Chrome UA
- `Referer: https://weixin.sogou.com/`
- `Accept-Language: zh-CN,zh;q=0.9`
- Cookies from a real Sogou visit (have to be harvested manually)

**Why this is hard to bypass:** Sogou uses Tencent's infrastructure (Tencent owns ~50% of Sogou) and has a financial interest in keeping WeChat content gated. This isn't a 5-minute captcha — it's IP-level rate limiting with no advertised unblock path.

## What to do when you don't have a URL

**Decision tree (in order of preference):**

1. **Re-ask IMA API** — even if the snapshot says `(no url)`, `get_media_info` may return a working URL. Try it once. If `code=0, url=...` → fetch. If `code=220030` → file-level reject, give up.
2. **Ask the user** — they may have the URL in browser history, chat logs, or the original WeChat reading history. Even a partial URL (`mp.weixin.qq.com/s/xxxx`) is enough for `fetch_wechat.py --url`.
3. **Sogou, with limits** — only if the user explicitly wants you to try. Then:
   - Search the article title (not the full title, often too long)
   - Make **at most 1-2** requests per IP per hour
   - If antispider fires, **stop** and report to the user
4. **Web archive (web.archive.org)** — sometimes has cached WeChat pages. Hit rate is ~10-20% for popular articles, ~0% for niche ones. Worth a quick check.
5. **Direct guess** — if the user knows the publisher and rough date, try `mp.weixin.qq.com/s/<random>` — won't work, but worth noting that **URLs are not guessable** (random base64).
6. **Accept defeat** — keep the metadata-only `.md` snapshot and move on. The skill's "no url" handling was designed for this.

## Why "just install Chrome and use Selenium" doesn't help

You'd think headless Chrome with realistic fingerprints would work, but:
- Sogou's fingerprinting checks for **canvas/WebGL hash**, **audio context**, **behavioral signals** (mouse movement, scroll timing)
- Even with `puppeteer-extra-plugin-stealth`, success rate is <30% on first try
- Detection → IP ban, often more aggressive than curl-based detection
- **Not worth the complexity** for one-off articles

**Sogou actively works against being scraped.** This is intentional, not a bug.

## Empirical evidence: what a sogou jump looks like before it 302s

```
$ curl -L -D - "https://weixin.sogou.com/link?url=dn9a_-gY295K..." -A "Chrome/120"
HTTP/1.1 302 Found
Server: nginx
Set-Cookie: ABTEST=2|1781842655|v1; expires=Sun, 19-Jul-26 04:17:35 GMT
Set-Cookie: SUID=9D3A0E017452A20B000000006A34C2DF; ...
Set-Cookie: black_passportid=1; domain=.sogou.com; path=/
Location: http://weixin.sogou.com/antispider/?from=%2Flink%3Furl%3Ddn9a_...

HTTP/1.1 301 Moved Permanently
Location: https://weixin.sogou.com/antispider/?from=...

HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8
<antispider challenge page — "请输入验证码" or JS challenge>
```

The `black_passportid=1` cookie is the kill signal. Don't ignore it.

## Related

- [`ima-api-codes.md`](ima-api-codes.md) — IMA-side error codes (220021 quota, 220030 file reject)
- SKILL.md §"Common Pitfalls" → Pitfall 1+2 for IMA fallback behavior
- SKILL.md §"Quick Start → Mode 1" for using a URL you already have
