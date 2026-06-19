# IMA OpenAPI Error Codes (session-specific notes)

Real codes observed fetching 84 WeChat articles from `kb_id=yxxf_cloud` on 2026-06-19.
**Not in the official IMA docs** — discovered empirically. May shift over time; verify with a test call before betting a batch on it.

| Code | Message (zh) | What it actually means | Recovery |
|------|--------------|------------------------|----------|
| `0` | success | url_info.url present → fetch it | curl + MicroMessenger UA |
| `0` (no url) | success but `data.url_info.url` is empty/null | **File-level reject.** The article exists in your KB but IMA won't give you a URL for it. | No API fix. Try: (a) open IMA desktop client and copy HTML, (b) sogou WeChat search, (c) skip. |
| `200001` | (rate limit, generic) | Per-day-per-KB quota exhausted. | Wait until tomorrow, re-run with `--filter` on remaining items. |
| `220021` | "资料获取次数已达上限，请明天再尝试" | Same as 200001 — quota, not file-level. | Same: wait. Do NOT retry; each call counts. |
| `220030` | "该文件获取失败，请至ima内查看处理" | **File-level reject.** IMA has blacklisted this specific article. Quota may be fresh. | No recovery via API. Note in the metadata, move on. |
| `429` | (rate limit, generic) | Per-minute throttle, not per-day. | Sleep 30s, retry. |

## Diagnostic flow (copy-pasteable)

```bash
# Test ONE media_id, see what IMA returns
node -e "
const {imaApi} = require('/home/ubuntu/skills/ima-skills/ima_api.cjs');
(async () => {
  const t = await imaApi('openapi/wiki/v1/get_media_info', {media_id: 'PASTE_MEDIA_ID_HERE'});
  process.stdout.write(t);
})();
"
```

Look at `code` and `data.url_info.url`:
- `code=0` + `url` non-empty → safe to curl
- `code=0` + `url` empty/null → file-level reject, do not retry, skip
- `code=220021` → quota, stop the whole batch until tomorrow
- `code=220030` → file-level reject for THIS article, can continue to next

## Quota heuristics

- One `get_media_info` call counts as 1 against the daily quota.
- Empirically: ~50-100 successful fetches per day per `kb_id` before `220021` fires.
- The quota is **per KB**, not per account. Two KBs = 2x quota.
- Each retry against a rate-limit code counts. Don't loop.

## Three different "no url" failures, three different meanings

1. **Snapshot says `(no url)`** → IMA didn't record the source URL when you saved the article. **Not** a sign the article is gone. The API may still return a working URL.
2. **API returns `code=0, data.url_info.url=null`** → IMA knows about the article but refuses to give a URL right now (file-level reject).
3. **API returns `code=220021`** → Quota exhausted; the article may be fine, you just can't ask today.

The fetch script's `get_url()` returns `None` for all three, but the reasons differ. Log them separately if you want a real picture.

## What this skill does NOT do

- It does not auto-retry 220030 (no recovery, would just waste quota).
- It does not auto-retry 220021 across days (that's a cron job, not a one-shot script).
- It does not try alternative sources (sogou, QQ search). Add a separate "find URL via web search" step in the calling pipeline if you need that.
