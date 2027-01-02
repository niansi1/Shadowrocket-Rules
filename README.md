# Shadowrocket Rules

个人 Shadowrocket 分流配置。当前版本 `v2027.01.02`，Google 产品统一走「🔍 谷歌服务」，默认日本。Claude、OpenAI 等在线 AI 服务默认走美国手选节点，国内服务默认直连。[上游基线](https://github.com/LingJingMaster/Shadowrocket-Rules/commit/099ff98126040059a8ea830248a76751eeaafe0c) · [版本记录](CHANGELOG.md)

## 手机订阅

1. 在 Shadowrocket「配置」页点 `+`，粘贴下面的地址下载并选中启用。
2. 首页添加自己的机场节点订阅，将「全局路由」设为「配置」。
3. 在 `🤖 AI 服务` 中选择 `🇺🇸 美国手选`，再选一个具体节点。节点名称支持 `US`、`USA`、`美国`、`美东`、`美西`、美国主要城市名或国旗。App 可能会记住旧的组选择。
4. 在 `🔍 谷歌服务` 里选择 Google 的出口。Gemini、搜索、YouTube 和 Gmail 共用这个选择。
5. 已订阅的手机在「配置」页更新远程配置，再刷新规则集。原 `HB-Shadowrocket.conf` 地址也可以直接更新。
6. 如有名为 `hy2-us`、`vless-reality-us` 的本地节点，可在「🚀 节点选择」「🔍 谷歌服务」「Ⓜ️ 微软服务」「🌍 非中国」「🐟 漏网之鱼」中选择 `🇺🇸 wg-us 双线`，hy2 连接失败时自动回退 vless，恢复后自动切回。

```text
https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/main/Shadowrocket.conf
```

手选可避免自动测速切换节点。机场仍可能调整该节点的出口 IP。[日常订阅](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/main/Shadowrocket.conf) · [兼容订阅](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/main/HB-Shadowrocket.conf)

## 默认分流

| 服务 | 策略 |
|---|---|
| Gemini、AI Studio、NotebookLM、Firebase AI、Vertex AI、Gemini Code Assist 及沙箱 | 🔍 谷歌服务 → 🇯🇵 日本节点 |
| Workspace 侧栏的 Gemini 专用接口、Antigravity、Gemma 官方模型文档、Flow、Jules、Opal、Stitch、DeepMind | 🔍 谷歌服务 → 🇯🇵 日本节点 |
| ChatGPT、Claude、Grok、Copilot、OpenRouter、Perplexity、Azure OpenAI 资源域 | 🤖 AI 服务 → 🇺🇸 美国手选 |
| Groq API、Mistral、Character.AI、Poe、You.com、Together API、Replicate | 🤖 AI 服务 → 🇺🇸 美国手选 |
| Cursor、Codeium、Windsurf、Stability、Runway、Midjourney、Suno | 🤖 AI 服务 → 🇺🇸 美国手选 |
| Hugging Face 主站、模型和数据集下载（含 CDN、Xet 的 `hf.co` 子域） | 🌍 非中国 → PROXY |
| Google 搜索、登录、Gmail 网页及邮件协议、Drive、Google Voice、翻译、YouTube 及其媒体 CDN | 🔍 谷歌服务 → 🇯🇵 日本节点 |
| Outlook、Yahoo、Yandex 及 iCloud 国际版的邮件协议端点 | 📧 邮件服务 → PROXY |
| iCloud 国内版邮箱 `mail.icloud.com.cn` | 🍏 苹果服务 → DIRECT |
| App Store 图片、CloudKit 通用入口、Private Relay 的 `mask.icloud.com`、`mask-h2.icloud.com` | 🍏 苹果服务 → DIRECT |
| Siri 及指定的 Apple Intelligence 接口 | 🤖 AI 服务 → 🇺🇸 美国手选 |
| 微信、QQ 图片、腾讯指定 HTTPDNS IP、豆包、DeepSeek、`xet.tech` | 🔒 国内服务 → DIRECT |
| 其他命中 BlockHttpDNS 的请求 | 🧱 DNS 防泄露 → REJECT |
| 汇丰香港及其他香港银行 / 券商 | 银行默认 DIRECT，券商默认 🇭🇰 香港节点 |

Grok 主站和 API 使用 AI 出口，指定附件主机 `agent-stores.s3.us-east-1.amazonaws.com` 直连。普通 Bing 搜索、通用客服、语音和统计 SDK 依据自身域名匹配后续规则。同主机内的搜索、登录或共享服务可能服务于多个功能。可在手机的连接日志中查看实际命中项。

## 国内通话与 HTTPS 重定向

默认订阅按原分流处理 UDP 通话，并优先放行微信、QQ 和 `119.29.29.98/31` 的国内例外。`dm.wo.com.cn` 按国内域名规则处理。

使用 iCloud+ 专用代理时，`mask.icloud.com` 和 `mask-h2.icloud.com` 默认走苹果组直连。Apple 公布的服务地区中未列中国大陆，能否使用取决于所在地区和网络。[Apple 地区列表](https://www.apple.com/ios/feature-availability/#icloud-private-relay)

如需开启上游的 WebRTC 端口限制，可在「配置 → 模块 → +」添加并启用下面的模块。它先把 GeoIP 判断为中国大陆的目标交给国内组，再把其他目标的 UDP 3478、5349 和 19302–19309 交给 `🛡️ WebRTC 防泄露`，该组默认拒绝。模块可能影响使用境外中继的通话，可在同一页面关闭。[可选 WebRTC 模块](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/refs/tags/v2027.01.02/modules/WebRTC.sgmodule)

`g.cn`、`www.g.cn`、`google.cn` 和 `www.google.cn` 有指向 Google 的 302 重定向。HTTPS 重写仅在手机已为该配置开启 HTTPS 解密并信任其证书时生效。Google AI 分流按域名匹配，可独立使用。

## 固定版本与回退

日常订阅随 `main` 更新，其八个仓库规则集绑定到同一版标签。blackmatrix7 公共规则在日常版跟随上游。下方固定版的自更新地址、本仓库规则和外部规则都指向对应标签或提交。

| 版本 | 手机配置 |
|---|---|
| v2027.01.02 | [固定当前版本](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/refs/tags/v2027.01.02/releases/v2027.01.02.conf) |
| v2026.12.31.2 | [回到上一版本](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/refs/tags/v2026.12.31.2/releases/v2026.12.31.2.conf) |
| v2026.12.31.1 | [固定版本](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/refs/tags/v2026.12.31.1/releases/v2026.12.31.1.conf) |
| v2026.12.11.2 | [固定版本](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/refs/tags/v2026.12.11.2/releases/v2026.12.11.2.conf) |
| v2026.12.11.1 | [固定版本](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/refs/tags/v2026.12.11.1/releases/v2026.12.11.1.conf) |
| v2026.12.11 | [固定版本](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/refs/tags/v2026.12.11/releases/v2026.12.11.conf) |
| v2026.10.02 | [固定 10 月版本](https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/refs/tags/v2026.12.11/releases/v2026.10.02.conf) |

如需回退，把上一版本地址粘贴到「配置 → +」并启用。以后要继续跟随新版本，再选回日常订阅。

## 维护和校验

GitHub Actions 在推送到 `main`、提交 PR 以及每周一运行检查。基线比较使用固定的 LingJingMaster 提交，普通克隆可以直接运行。Python 3.10 及以上即可。[校验记录](https://github.com/niansi1/Shadowrocket-Rules/actions/workflows/verify.yml)

```bash
python scripts/build_config.py --check
python scripts/verify_config.py --baseline --refresh --check-drift --google-reference
```

- 主配置维护 Google AI 的具体规则。`Google.list` 维护普通 Google（含 Google Voice），`AI.list` 维护其他 AI 平台。Apple、ApplePush、HSBC、香港银行和券商五个规则文件与固定上游提交一致。`Mail.list` 保留其他邮件端点，Gmail 的 IMAP、POP3 和 SMTP 由谷歌组处理。Apple 的补充域名集另由 blackmatrix7 的 `Apple_Domain.list` 提供。
- 校验会展开外部规则，检查节点筛选、策略默认值、重写与 MITM 主机、域名首条命中以及腾讯 IP 和可选 WebRTC 例外。规则冲突报告使用域名、后缀、关键词和通配符能确定的覆盖关系。与已审阅的 blackmatrix7 快照比较，新出现的跨策略覆盖会令检查失败。`--show-overlaps` 可查看冲突双方。
- 更新规则时在主配置头部设置新版本，运行 `python scripts/build_config.py` 生成兼容入口、列表计数和固定版文件。发布时将提交与同名标签一起推送，如 `git push --atomic origin main v2026.12.11.2`。发布后可运行 `python scripts/verify_config.py --published` 核对手机实际下载的文件。公开地址返回旧内容时，校验会在 10 秒和 20 秒后依次重读，最多检查三次。
- CI 另在 macOS 使用 Apple Foundation 检查美国自动、美国手选和其他节点组对同一组节点名称的匹配结果。设备使用的节点、GeoIP 结果、通话和证书状态，以手机上的连接日志为准。

Google AI 域名参考 [v2fly](https://github.com/v2fly/domain-list-community/blob/master/data/google-deepmind)、[Firebase AI](https://firebase.google.com/docs/reference/ai-logic/rest) 和 [Vertex AI](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/locations)。项目采用 [MIT 许可证](LICENSE)。
