# 📄 WeChat Article Fetcher — 微信公众号文章抓取器

> **将微信公众号文章抓取为自包含、可离线阅读的 HTML 文件**  
> 支持单篇文章 URL 抓取与 IMA 知识库批量导出

[![Version](https://img.shields.io/badge/version-2.0.0-blue.svg)]()
[![License](https://img.shields.io/badge/license-GPL-3.0-green.svg)]()
[![Platform](https://img.shields.io/badge/platform-linux%20%7C%20macOS-lightgrey)]()

---

## 📖 项目简介

微信公众号的文章受反爬 CSS 保护（`#js_content { visibility: hidden }`），且依赖 JavaScript 渲染。直接在浏览器打开 `mp.weixin.qq.com` 链接，会得到空白页面或仅有标题的简化版本。

**WeChat Article Fetcher** 解决了这个问题：它以移动端 MicroMessenger 用户代理请求文章，获取完整的原始 HTML，然后注入 4 项 CSS 修复，最终输出一份**单个文件、无需网络、开箱即读**的 HTML 文档。

代码库包含 4 个 Python 脚本和 6 份参考文档，经实战检验，已从真实 IMA 知识库成功抓取 41 篇公众号文章。

---

## ✨ 功能特性

| 特性 | 说明 |
|------|------|
| **单 URL 抓取** | 直接输入 `mp.weixin.qq.com/s/xxx` 链接即可抓取 |
| **IMA 知识库批量导出** | 对接 IMA OpenAPI，批量过滤 `wechatarticle_` 前缀的稿件 |
| **CSS 可见性修复** | 覆盖 `#js_content { visibility: hidden }`，无需 JS 即可阅读 |
| **桌面端阅读优化** | 11 条 CSS 规则，将移动端排版适配为 780px 宽屏阅读体验 |
| **封面图移除** | 默认移除顶部大图封面（支持 `--keep-cover` 保留） |
| **三级噪声过滤** | `safe` / `normal` / `strict`，从去工具栏到仅保留正文 |
| **惰性图片修复** | 自动将 `data-src` 转为 `src`，图片立即可见 |
| **幂等处理** | 重复运行不产生副作用，每个修复都有自身标记检测 |
| **参考文档完善** | 涵盖 IMA 错误码、搜狗反爬机制、H5 Web Component 目录等 |

---

## 🚀 快速开始

### 环境要求

- Python 3.8+
- `curl`（用于获取微信页面）
- `node`（仅 IMA 批量模式需要，用于调用 IMA API）
- Python 依赖：`requests`、`beautifulsoup4`

```bash
pip install requests beautifulsoup4
```

### 模式一：单篇 URL 抓取（无需 IMA）

```bash
python scripts/fetch_wechat.py \
  --url "https://mp.weixin.qq.com/s/abc123xyz" \
  --out ./article.html
```

**已知可用的测试链接：**
```
https://mp.weixin.qq.com/s/_At08VDpI_I5rH3EETfN1g
```

### 模式二：IMA 知识库批量抓取

```bash
# 1. 确认 IMA 凭据已配置
test -f ~/.config/ima/client_id && test -f ~/.config/ima/api_key \
  && echo "✅ IMA 凭就 OK" || echo "⚠️ 请先配置 IMA 凭据"

# 2. 运行批量抓取
python scripts/fetch_wechat.py \
  --items ~/ima-kb-items-backup.json \
  --out ~/wechat-archive
```

JSON 输入格式（每个条目至少包含以下字段）：

```json
{
  "media_id": "wechatarticle_d891bce82003b...",
  "media_type": 6,
  "title": "文章标题"
}
```

> ⚠️ **关键过滤规则**：按 `media_id.startswith('wechatarticle_')` 过滤，而非 `media_type`。`media_type=6` 是广义类型，包含网页链接、PDF、图片等。

---

## 🧩 使用场景

### ✅ 适用场景

| 场景 | 说明 |
|------|------|
| **备份与归档** | 将重要公众号文章保存为离线 HTML，防止被删除或付费墙锁定 |
| **镜像与离线阅读** | 在无网络环境下阅读微信文章（飞机、地铁、偏远地区） |
| **IMA 知识库导出** | IMA 中 `media_type=3`（笔记）和 `media_type=6`（外链）的文章 |
| **微信限流绕过** | 遇到 `220021`（配额耗尽）或 `220030`（文件拒绝）时，用已有 URL 直接抓取 |
| **内容管理** | 将微信公众号文章整合到个人知识库、笔记系统或静态博客 |

### ❌ 不适用场景

- **没有 URL 且不在 IMA 中的文章**——参见参考文档中的搜狗搜索决策树（效率极低）
- **纯 Markdown / PDF / 图片类内容**——请使用其他专用工具
- **激进突破 IMA 配额**——每天每个知识库约 50-100 次调用，超额会被封禁至次日

---

## 🔧 工作原理

```
┌─────────────────────┐                    ┌────────────────────┐
│  IMA 知识库          │                    │  输出 HTML 文件    │
│  (items.json)       │                    │                    │
└──────────┬──────────┘                    └─────────▲──────────┘
           │                                         │
           │ ① 过滤：media_id 以                      │ ④ 写入自包含 HTML
           │    "wechatarticle_" 开头                 │    注入 4 项修复
           │                                         │    到 <head> 中
           ▼                                         │
┌─────────────────────┐                    ┌─────────┴──────────┐
│ Step 1: 获取 URL    │                    │ Step 3: 获取 HTML  │
│ POST /openapi/wiki/ │                    │ curl + User-Agent: │
│ v1/get_media_info   │                    │  MicroMessenger    │
│                     │                    │  移动端 UA         │
│ → data.url_info.url │                    │                    │
└──────────┬──────────┘                    └─────────▲──────────┘
           │                                         │
           │ ② mp.weixin.qq.com/s/xxx URL            │ ③ GET 请求带 Referer
           └─────────────────────────────────────────┘
```

**两步抓取流程：**
1. 通过 IMA API 获取文章的原始 URL
2. 使用移动端 MicroMessenger UA 请求微信页面

> 注意：**没有 MicroMessenger UA 的直接请求**会返回简化版页面（约 10KB，无图片、无格式、无正文）。

---

## 🛠 四项修复（注入到 `<head>` 中）

输出 HTML 是在原始微信页面基础上，向 `<head>` 中注入 **4 个独立的 CSS/Style 块**。每个修复互相独立且幂等。

| # | 修复 | 默认 | 说明 |
|---|------|------|------|
| 1 | **CSS 可见性修复** | ✅ 开启 | 覆盖 `#js_content { visibility: hidden }`，正文无需 JS 即可显示 |
| 2 | **桌面端布局优化** | ✅ 开启 | 将移动端排版重设为 780px 宽度、17px 字号、1.75 行高 |
| 3 | **封面图移除** | ✅ 开启 | 移除顶部大图封面（`--keep-cover` 可保留） |
| 4 | **噪声过滤** | ✅ `safe` | 三级强度，从去工具栏到仅保留正文+图片 |

> 详细 CSS 规则和实现原理见 `references/css-fixes.md` 和 `references/noise-stripper.md`。

---

## 🎯 三级噪声过滤

通过 `--noise-level` 参数控制过滤强度，级别逐级累加。

| 级别 | CLI 参数 | 移除内容 | 保留内容 |
|------|----------|----------|----------|
| 🟢 **safe**（默认） | `--noise-level safe` | 底部工具栏、PC 二维码、广告容器、赞赏提示、加载动画 | 标题、作者、日期、正文、全部图片 |
| 🟡 **normal** | `--noise-level normal` | 上方所有 + 元信息区、作者卡片、小说卡片、分享提示、标签 | 标题、正文、全部图片 |
| 🔴 **strict** | `--noise-level strict` | 上方所有 + 原创标识、相关阅读、评论区、历史记录、`<mp-*>` H5 组件 | 正文 + 图片（仅此而已） |

```bash
# 使用 strict 级别
python scripts/fetch_wechat.py --url "..." --out ./article.html --noise-level strict
```

### 独立使用噪声过滤（对已抓取的文件）：

```bash
python scripts/strip_noise.py /path/to/article.html              # safe（默认）
python scripts/strip_noise.py /path/to/article.html --level normal
python scripts/strip_noise.py /path/to/article.html --level strict
python scripts/strip_noise.py --list                              # 查看各级别作用
```

---

## 📡 IMA API 错误码速查

| 状态码 | 含义 | 处理方法 |
|--------|------|----------|
| `0` + 有 URL | ✅ 成功 | 直接请求文章 |
| `0` + 无 URL | ⚠️ 文件级拒绝 | 尝试桌面端 IMA 手动复制 HTML，或跳过 |
| `200001` | ⏳ 每日配额耗尽 | 等待次日重试，不要重复请求 |
| `220021` | ⏳ 资料获取次数已达上限 | 同上，次日重试 |
| `220030` | ⛔ 该文件获取失败 | 文件被拉黑，跳过该文章，不影响其他 |
| `429` | ⏳ 每分钟速率限制 | 暂停 30 秒后重试 |

> 完整说明见 `references/ima-api-codes.md`。

---

## 📂 项目结构

```
wechat-article-fetcher-cn/
├── README.md                         # 本文件
├── SKILL.md                          # 技能文档（英文，含技术细节）
├── _meta.json                        # 元数据
├── scripts/
│   ├── fetch_wechat.py               # 主抓取脚本（URL 模式 + IMA 批量模式）
│   ├── strip_noise.py                # 独立噪声过滤器
│   ├── remove_cover.py               # 独立封面移除工具
│   └── verify_fix.py                 # 自动化验证脚本
└── references/
    ├── css-fixes.md                  # CSS 可见性 + 桌面布局 + 封面移除（完整规则）
    ├── noise-stripper.md             # 三级噪声过滤规则表 + 实现模式
    ├── ima-api-codes.md              # IMA 错误码速查 + 诊断流程
    ├── wechat-discovery.md           # 超越 IMA：搜狗发现、反爬机制、决策树
    ├── injection-testing.md          # 噪声规则验证方法（合成夹具 + 结构正则）
    └── wechat-h5-components.md       # 所有已知 <mp-*> Web 组件目录
```

---

## 🔗 与相关技术的关系

| 技术 / 项目 | 关系 |
|-------------|------|
| **IMA OpenAPI** | 本工具通过 IMA 接口获取文章 URL（批量模式依赖 `get_media_info` 端点） |
| **搜狗微信搜索** | IMA 之外唯一可用的公开来源，但反爬机制极强（1-2 次请求即触发 IP 封禁） |
| **BeautifulSoup** | 本工具使用基于栈的匹配器处理嵌套 div；在不确定时回退到 BeautifulSoup 的 `decompose()` |
| **MicroMessenger UA** | 核心技巧——模仿微信客户端 UA 才能获取完整 HTML |
| **Web Archive** | 备选来源，热门文章缓存命中率约 10-20% |
| **Selenium / Puppeteer** | 对抗搜狗反爬效果不佳（<30% 成功率），本工具不依赖 |


## ⚠️ 常见陷阱

1. **混淆 `media_type` 与 `media_id`**——用 `media_id.startswith('wechatarticle_')` 而非 `media_type` 过滤
2. **桌面 UA 获取简化页面**——必须使用移动端 MicroMessenger UA
3. **`220021` 配额耗尽后继续重试**——每次调用都计费，停止并在次日重试
4. **正则处理嵌套 div**——请使用栈匹配器而非非贪婪 `.*?` 正则
5. **`mp-*` 组件可能包含内容**——`<mp-common-videosnap>` 是视频嵌入，不要简单移除

---

## 📝 验证清单

### 每篇文章

- [ ] 正文可见（不少于 300 字符纯文本）
- [ ] 图片成功加载（`data-src` → `src` 转换生效）
- [ ] 原始布局保留（div、引用、代码块格式完整）
- [ ] 页面底部有指向 `mp.weixin.qq.com` 的原始链接
- [ ] 无控制台报错（Chrome DevTools → Console）

### 批量抓取前

- [ ] IMA 凭据已就位（`~/.config/ima/client_id` 和 `~/.config/ima/api_key`）
- [ ] 输出目录可写
- [ ] 先用一篇测试配额剩余
- [ ] 至少一篇文章验证修复生效（正文 > 300 字符）

---

## 📜 许可证

GPL-3.0 License © 2026 云下飞

---

> **实战数据**：2026-06-19 从真实 IMA 知识库（`yxxf_cloud`，共 94 项）经实战检验：成功抓取 41 篇，43 篇因 IMA API 限制留为元数据。
