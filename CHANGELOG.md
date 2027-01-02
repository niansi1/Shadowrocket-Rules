# 版本记录

## v2027.01.02

- 补齐全天日志实测落入漏网之鱼的国内域名直连：得物（`dewu.com`、`dewucdn.com`）、抖音电商图片（`ecombdimg.com`）、网易 CDN（`ndcpp.com`）。Steam 静态 CDN 按用户意愿保持代理。

## v2026.12.31.2

- iCloud 国内版邮箱 `mail.icloud.com.cn` 不再走邮件服务绕代理，改由 Apple.list 的苹果组直连，修复 IMAP 经美国节点频繁重连。
- 补齐日志实测落入漏网之鱼的国内域名直连：华为 GRS（`dbankcloud.eu/.asia`）、汽水音乐、小黑盒及字节、WPS、腾讯等 CDN。
- 五个地区 url-test 组 `tolerance` 由 0 改为 100，避免快 1ms 就切换节点、出口 IP 跳变。

## v2026.12.31.1

- 新增「🇺🇸 wg-us 双线」fallback 策略组：本地节点 `hy2-us` 优先，连接失败自动回退 `vless-reality-us`，hy2 恢复后自动切回；「🚀 节点选择」「🔍 谷歌服务」「Ⓜ️ 微软服务」「🌍 非中国」「🐟 漏网之鱼」均可选择该组。
- Sharkode 域名与武汉私有中转 IP 直连，避免被代理带走或 UDP 被拒。

## v2026.12.11.2

- Gemini、AI Studio、NotebookLM 和其他 Google AI 接口与搜索、Gmail、翻译和 YouTube 统一由「🔍 谷歌服务」选择出口，默认日本。Gmail 的 IMAP、POP3、SMTP 也走该组。
- Hugging Face 主站以及 `hf.co` 的 CDN、Xet 模型下载使用「🌍 非中国」，默认 PROXY。Claude、OpenAI 等在线 AI 服务使用「🤖 AI 服务」，默认美国手选。

## v2026.12.11.1

- Hugging Face 的 `hf.co` 及子域走 AI 服务。访问主站后跳转到 CDN 或 Xet 下载模型时，使用同一策略组。
- 美国节点筛选采用显式大小写和分隔符，避免客户端对后行断言、内联标志的兼容差异。自动校验使用 Python 和 macOS 的 Apple Foundation 检查节点名称。
- 发布校验在公开地址暂时返回旧文件时等待并重试。README 补充了 Private Relay 的地区说明，以及 `gemma.ai` 作为 Google Gemma 官方文档站的用途。

## v2026.12.11

- Google AI 增加 Firebase AI、Code Assist 的两个沙箱、Workspace 侧栏的专用接口以及 Gemma。普通 Google 和 Google Voice 默认走日本。
- 增加 Azure OpenAI、GitHub Copilot 代理、Groq、Mistral、Hugging Face、Cursor、Codeium、Windsurf、Together、Replicate 等 AI 站点和 API。
- App Store 图片、CloudKit 和 Private Relay 的五个通用域回到苹果组。缩小通用语音、统计、客服、验证服务及 Claude/OpenAI 关键词的匹配范围。Grok 主站继续走 AI，指定附件域直连。
- 修复美国节点筛选，美东、美西和美国城市名可选，AUS、RUS、BUSAN 按各自地区处理。修复 `g.cn` 和 `google.cn` 四个主机的 302 重写边界及 HTTPS 解密名单。
- 同步微信、QQ 的真实 IP 与 HTTPDNS 例外，恢复腾讯两个 IP 的国内直连。WebRTC 端口拦截按需启用，日常订阅保留国内通话和联通域名的原有策略。
- 提供推送和每周校验、固定版本、手机回退入口。Apple 与 Google 列表计数及兼容配置由脚本生成。[配置与回退说明](README.md#固定版本与回退)

## v2026.10.02

- 以 LingJingMaster `f6b1652` 为基础，将 Google AI 分到 AI 服务，并提供美国手选组。2026 年 12 月整理的回退文件使用此提交的原始策略和当时的公共规则快照。[原提交](https://github.com/niansi1/Shadowrocket-Rules/commit/58cb0e295ad82bc7c83e9ae53ec4270069214b13)
