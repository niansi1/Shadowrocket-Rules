#!/usr/bin/env python3
"""Static Shadowrocket checks and first-match domain routing regressions.

Run with --refresh to check external lists, or reuse .git/rule-audit.
Repository lists are read locally; --published checks the uploaded copies too.
This does not emulate iOS, DNS, IP/GeoIP, protocol, URL or User-Agent matching.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fnmatch import fnmatchcase
import hashlib
from http.client import HTTPException
import ipaddress
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, urlopen
from urllib.parse import unquote

from build_config import PUBLIC, RAW, VERSION_PATTERN, build, release_versions
import rule_audit

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "Shadowrocket.conf"
ALIAS = "HB-Shadowrocket.conf"
OWN_URL = "https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/main/"
UPSTREAM = "099ff98126040059a8ea830248a76751eeaafe0c"
SOURCE_URLS = ("https://raw.githubusercontent.com/LingJingMaster/Shadowrocket-Rules/refs/heads/main/",
               "https://raw.githubusercontent.com/LingJingMaster/Shadowrocket-Rules/main/")
AI, GOOGLE = "🤖 AI 服务", "🔍 谷歌服务"
DOMESTIC, MAIL, DNS_BLOCK = "🔒 国内服务", "📧 邮件服务", "🧱 DNS 防泄露"
BUILTINS = {"DIRECT", "PROXY", "REJECT"}
# Device-local nodes referenced by the wg-us fallback group; not shipped in the config.
LOCAL_POLICIES = {"hy2-us", "vless-reality-us"}
DOMAIN_TYPES = {"DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-WILDCARD"}
OTHER_TYPES = {"IP-CIDR", "IP-CIDR6", "IP-ASN", "GEOIP", "USER-AGENT", "URL-REGEX", "AND"}
REMOTE_TYPES = {"RULE-SET", "DOMAIN-SET"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def lines(text):
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line and not line.startswith(("#", ";")):
            yield number, line


def fields(line):
    """Split top-level commas, keeping logical rules and regex groups intact."""
    result, start, depth = [], 0, 0
    for index, char in enumerate(line):
        if char == "(" and (not index or line[index - 1] != "\\"):
            depth += 1
        elif char == ")" and (not index or line[index - 1] != "\\"):
            depth -= 1
        elif char == "," and depth == 0:
            result.append(line[start:index].strip())
            start = index + 1
    require(depth == 0, f"Unbalanced parentheses: {line}")
    result.append(line[start:].strip())
    return result


@dataclass(frozen=True)
class Rule:
    kind: str
    value: str
    policy: str
    source: str


def parse_rule(line, source, policy=None):
    parts = fields(line)
    kind = parts[0]
    require(kind in DOMAIN_TYPES | OTHER_TYPES | REMOTE_TYPES | {"FINAL"},
            f"{source}: unsupported rule type {kind}")
    if kind == "FINAL":
        require(policy is None and len(parts) == 2, f"{source}: invalid FINAL")
        return Rule(kind, "", parts[1], source)
    minimum = 3 if policy is None else 2
    require(len(parts) >= minimum and parts[1], f"{source}: incomplete rule")
    value = parts[1]
    target = parts[2] if policy is None else policy
    options = parts[minimum:]
    require(all(option == "no-resolve" for option in options),
            f"{source}: unsupported trailing fields: {options}")
    if kind in DOMAIN_TYPES:
        require(not re.search(r"[\s,/]", value), f"{source}: invalid domain value {value}")
        require(kind == "DOMAIN-WILDCARD" or "*" not in value, f"{source}: unexpected wildcard")
    elif kind in {"IP-CIDR", "IP-CIDR6"}:
        ipaddress.ip_network(value, strict=False)
    elif kind == "IP-ASN":
        require(value.isdigit(), f"{source}: invalid ASN {value}")
    elif kind == "GEOIP":
        require(re.fullmatch(r"[A-Z]{2}", value), f"{source}: invalid country code")
    elif kind == "URL-REGEX":
        re.compile(value)
    elif kind in REMOTE_TYPES:
        require(value.startswith("https://"), f"{source}: remote URL must use HTTPS")
    return Rule(kind, value, target, source)


def parse_config(text):
    section, sections, rules = None, {}, []
    for number, line in lines(text):
        source = f"{CONFIG}:{number}"
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            require(section not in sections, f"{source}: duplicate section")
            sections[section] = {}
        elif section == "Rule":
            rules.append(parse_rule(line, source))
        elif section == "URL Rewrite":
            parts = line.split()
            require(len(parts) == 3 and parts[2] in {"301", "302", "307", "308"},
                    f"{source}: unsupported URL rewrite")
            re.compile(parts[0])
            require(parts[0] not in sections[section], f"{source}: duplicate rewrite")
            sections[section][parts[0]] = parts[1:]
        else:
            require(section is not None and "=" in line, f"{source}: expected key = value")
            key, value = (part.strip() for part in line.split("=", 1))
            require(key not in sections[section], f"{source}: duplicate key {key}")
            sections[section][key] = value
    require({"General", "Proxy", "Proxy Group", "Rule", "Host"} <= sections.keys(),
            "Missing required configuration section")
    groups = {}
    for name, value in sections["Proxy Group"].items():
        parts = fields(value)
        require(parts[0] in {"select", "url-test", "fallback", "load-balance", "random"},
                f"{name}: unsupported group type {parts[0]}")
        members, options = [], {}
        for part in parts[1:]:
            if "=" in part:
                key, option = part.split("=", 1)
                require(key not in options, f"{name}: duplicate group option {key}")
                options[key] = option
            else:
                members.append(part)
        require(members or options.get("policy-regex-filter"), f"{name}: empty group")
        if "policy-regex-filter" in options:
            re.compile(options["policy-regex-filter"])
        default = options.get("policy-select-name")
        if default:
            require(default in members, f"{name}: default {default} is not a member")
        if "select" in options:
            require(options["select"].isdigit(), f"{name}: invalid default index")
            if not options.get("policy-regex-filter"):
                require(int(options["select"]) < len(members), f"{name}: default index out of range")
        groups[name] = (parts[0], members, options)
    policies = BUILTINS | LOCAL_POLICIES | groups.keys() | sections["Proxy"].keys()
    for name, (_, members, _) in groups.items():
        for member in members:
            require(member in policies, f"{name}: undefined policy {member}")
    for rule in rules:
        require(rule.policy in policies, f"{rule.source}: undefined policy {rule.policy}")
    require(rules and rules[-1].kind == "FINAL", "FINAL must be the last rule")
    require(sum(rule.kind == "FINAL" for rule in rules) == 1, "Expected one FINAL rule")

    def visit(name, chain):
        require(name not in chain, f"Policy group cycle: {' -> '.join(chain + [name])}")
        for member in groups[name][1]:
            if member in groups:
                visit(member, chain + [name])

    for name in groups:
        visit(name, [])
    return sections, groups, rules


def normalized(content):
    return content.decode("utf-8-sig").replace("\r\n", "\n")


def local_list(url):
    if not url.startswith(RAW):
        return None
    match = re.fullmatch(r"(?:main|refs/tags/" + VERSION_PATTERN + r")/([A-Za-z0-9_]+\.list)",
                         unquote(url[len(RAW):]))
    require(match, f"Invalid repository list URL: {url}")
    return ROOT / match[1]


def download(url, *, expected=None):
    request = Request(url, headers={"User-Agent": "Shadowrocket-Rules-static-check/2.0"})
    for attempt, delay in enumerate((0, 10, 20)):
        if delay and expected is not None:
            print(f"Rechecking {url} in {delay}s", flush=True)
            time.sleep(delay)
            request.add_header("Cache-Control", "no-cache")
        try:
            with urlopen(request, timeout=40) as response:
                content = normalized(response.read())
        except (OSError, HTTPException) as error:
            if attempt == 2:
                raise OSError(f"Download failed for {url}: {error}") from error
            continue
        if expected is None or content == expected:
            return content
    raise ValueError(f"Published content still differs from the local file after 3 checks: {url}")


def load_lists(rules, refresh, cache, published):
    urls = sorted({rule.value for rule in rules if rule.kind in REMOTE_TYPES})

    def fetch(url):
        local = local_list(url)
        if local:
            content = normalized(local.read_bytes())
            require(any(lines(content)), f"Empty repository list: {local}")
            if published:
                download(url, expected=content)
            return url, content, local, "published" if published else "local"
        path = cache / (hashlib.sha256(url.encode()).hexdigest() + ".list")
        cached = path.exists() and not refresh
        if cached:
            content = path.read_text(encoding="utf-8-sig")
        else:
            content = download(url)
            require(any(lines(content)), f"Empty remote list: {url}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        require(any(lines(content)), f"Empty rule list: {url}")
        return url, content, path, "cached" if cached else "downloaded"

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(fetch, urls))
    counts = Counter(mode for _, _, _, mode in results)
    print("Rule lists: " + ", ".join(f"{count} {mode}" for mode, count in sorted(counts.items())) + ".")
    if counts["cached"]:
        print("Cached files do not prove current remote availability.")
    return {url: content for url, content, _, _ in results}


def expand(rules, contents):
    expanded = []
    for rule in rules:
        if rule.kind not in REMOTE_TYPES:
            expanded.append(rule)
            continue
        for number, line in lines(contents[rule.value]):
            source = f"{rule.value}:{number}"
            if rule.kind == "DOMAIN-SET":
                # A leading dot denotes this domain and its subdomains.
                kind = "DOMAIN-SUFFIX" if line.startswith(".") else "DOMAIN"
                entry = parse_rule(f"{kind},{line.lstrip('.')}", source, rule.policy)
            else:
                entry = parse_rule(line, source, rule.policy)
            require(entry.kind not in REMOTE_TYPES, f"{source}: nested remote lists are unsupported")
            expanded.append(entry)
    return expanded


def match(domain, rules):
    domain = domain.lower().rstrip(".")
    for rule in rules:
        value = rule.value.lower()
        if (rule.kind == "FINAL"
                or rule.kind == "DOMAIN" and domain == value
                or rule.kind == "DOMAIN-SUFFIX" and (domain == value or domain.endswith("." + value))
                or rule.kind == "DOMAIN-KEYWORD" and value in domain
                or rule.kind == "DOMAIN-WILDCARD" and fnmatchcase(domain, value)):
            return rule
    raise ValueError(f"No domain/final match for {domain}")


# Representative browser, mobile, streaming, developer and shared-service cases.
# These are deliberate expectations, not generated from the configuration itself.
GOOGLE_CASES = """
gemini.google.com gemini.google gemini.gstatic.com robinfrontend-pa.googleapis.com
geminiweb-pa.clients6.google.com
geller-pa.googleapis.com aistudio.google.com webchannel-alkalimakersuite-pa.clients6.google.com
generativelanguage.googleapis.com notebooklm.google notebooklm.google.com
notebooklm-pa.googleapis.com labstailwind.pa.googleapis.com
jules.google.com labs.google flow.google.com opal.google stitch.withgoogle.com
cloudaicompanion.googleapis.com cloudcode-pa.googleapis.com aicode.googleapis.com
antigravity.google antigravity-pa.googleapis.com deepmind.google
aiplatform.googleapis.com us-central1-aiplatform.googleapis.com europe-west4-aiplatform.googleapis.com
asia-northeast1-aiplatform.googleapis.com
cloudcode-pa.sandbox.googleapis.com daily-cloudcode-pa.sandbox.googleapis.com
firebasevertexai.googleapis.com appsgenaiserver-pa.clients.google.com
appsgenaiserver-pa.clients6.google.com appsgenaiserver-pa.googleapis.com gemma.ai
www.google.com www.google.com.hk accounts.google.com mail.google.com gmail.com
drive.google.com docs.google.com maps.google.com photos.google.com
www.gstatic.com fonts.googleapis.com storage.googleapis.com oauth2.googleapis.com
www.googleapis.com apis.google.com lh3.googleusercontent.com voice.google.com voice.telephony.goog
translate.googleapis.com translate-pa.googleapis.com imap.gmail.com smtp.gmail.com pop.gmail.com
www.youtube.com youtu.be music.youtube.com i.ytimg.com rr1---sn.example.googlevideo.com youtubei.googleapis.com
""".split()
AI_CASES = """
api.openai.azure.com my-resource.openai.azure.com copilot-proxy.githubusercontent.com
api.groq.com mistral.ai character.ai poe.com you.com api.together.xyz
api2.cursor.sh cursor.com codeium.com windsurf.com replicate.com stability.ai
runwayml.com midjourney.com suno.com grok.com x.ai chatgpt.com api.openai.com claude.ai api.anthropic.com
guzzoni.apple.com gspe1-ssl.ls.apple.com
""".split()
DOMESTIC_CASES = """
www.baidu.com www.bilibili.com doubao.com www.jd.com deepseek.com deepseeksvc.com
dns.weixin.qq.com dns.weixin.qq.com.cn weixin.com
multimedia.nt.qq.com.cn img.qpic.cn qlogo.cn xet.tech dm.wo.com.cn
""".split()
MAIL_CASES = """
outlook.office365.com p14-imap.mail.me.com imap.mail.yahoo.com
""".split()
NEGATIVE_CASES = """
hf.co.example.org nothf.co
notebooklm.google.example.com labs.google.example.org example-labs.google.com
notgemini.google.com gemini.gstatic.com.example.org notebooklm-pa.googleapis.com.example.org
aiplatform.googleapis.com.example.org us-central1-aiplatform.googleapis.com.example.org
api.statsig.com api-iam.intercom.io livekit.cloud unrelated.livekit.cloud
unrelated-claude.example help-anthropic.example openaiapi.example.org
firebasevertexai.googleapis.com.example.org api.groq.com.example.org
my-resource.openai.azure.com.example.org third-party.datadoghq.com
http-intake.logs.us5.datadoghq.com client-api.arkoselabs.com
""".split()


PRESERVED_CASES = [(domain, GOOGLE) for domain in GOOGLE_CASES]
PRESERVED_CASES += [(domain, DOMESTIC) for domain in DOMESTIC_CASES]
PRESERVED_CASES += [(domain, MAIL) for domain in MAIL_CASES]
PRESERVED_CASES += [(domain, DNS_BLOCK) for domain in ["dns.jd.com", "httpdns.alicdn.com"]]
PRESERVED_CASES += [(domain, "🍏 苹果服务") for domain in [
    "apps.mzstatic.com", "is1-ssl.mzstatic.com", "gateway.icloud.com",
    "ls.apple.com", "other.ls.apple.com", "mask.icloud.com", "mask-h2.icloud.com"]]
PRESERVED_CASES += [("www.bing.com", "Ⓜ️ 微软服务"), ("portal.azure.com", "Ⓜ️ 微软服务"),
                    ("agent-stores.s3.us-east-1.amazonaws.com", "DIRECT")]
PRESERVED_CASES += [("localhost.weixin.qq.com", "DIRECT"), ("www.apple.com", "🍏 苹果服务"),
                    ("www.hsbc.com.hk", "🏦 汇丰香港"), ("www.bochk.com", "🏦 香港银行"),
                    ("www.futuhk.com", "📈 券商服务")]
PRESERVED_CASES += [(host, "🌍 非中国") for host in
                    ("api.binance.com", "www.okx.com", "www.bybit.com", "www.coinbase.com",
                     "huggingface.co", "hf.co", "us.aws.cdn.hf.co", "cdn-lfs.hf.co",
                     "cas-bridge.xethub.hf.co", "cas-server.xethub.hf.co", "transfer.xethub.hf.co")]


def check_routes(rules):
    cases = [(domain, AI) for domain in AI_CASES] + PRESERVED_CASES
    failures = []
    for domain, expected in cases:
        found = match(domain, rules)
        if found.policy != expected:
            failures.append(f"{domain}: expected {expected}, got {found.policy} ({found.source})")
    for domain in NEGATIVE_CASES:
        found = match(domain, rules)
        if found.policy == AI:
            failures.append(f"{domain}: lookalike/shared endpoint incorrectly matched AI ({found.source})")
    require(not failures, "Routing regression(s):\n  " + "\n  ".join(failures))
    print(f"Domain routing: {len(cases) + len(NEGATIVE_CASES)} representative cases passed.")


def check_baseline(ref, sections, groups, rules):
    """Compare maintained behavior with an immutable upstream revision on a fresh clone."""
    bare_hash = re.fullmatch(r"[0-9a-f]{40}", ref)
    if bare_hash:
        revision = ref
    else:
        verified = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options",
                                   ref + "^{commit}"], cwd=ROOT, text=True, capture_output=True)
        require(verified.returncode == 0, f"Unavailable baseline {ref}. Use --baseline for the pinned revision.")
        revision = verified.stdout.strip()
    local = subprocess.run(["git", "cat-file", "-e", revision + "^{commit}"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0

    def original(name):
        if local:
            return normalized(subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=ROOT))
        return download(f"https://raw.githubusercontent.com/LingJingMaster/Shadowrocket-Rules/{revision}/{name}")

    unchanged_lists = ("Apple.list", "ApplePush.list", "HK_Banks_Direct.list",
                       "HK_Broker.list", "HSBC_HK.list")
    names = (CONFIG, "Google.list", "Mail.list", *unchanged_lists)
    with ThreadPoolExecutor(max_workers=6) as pool:
        upstream = dict(zip(names, pool.map(original, names)))
    for name in unchanged_lists:
        require(normalized((ROOT / name).read_bytes()) == upstream[name], f"Upstream list changed: {name}")
    gmail_rules = {f"DOMAIN,{protocol}.gmail.com" for protocol in ("imap", "pop", "smtp")}
    upstream_mail = [line for _, line in lines(upstream["Mail.list"]) if line not in gmail_rules]
    local_mail = [line for _, line in lines((ROOT / "Mail.list").read_text(encoding="utf-8-sig"))]
    require(local_mail == upstream_mail, "Only Gmail transports should leave the upstream mail policy")
    ordinary = rule_audit.check_upstream_google(rules, upstream["Google.list"])
    # Upstream also lists DeepMind in its ordinary Google section. It is owned by our inline AI rules.
    expected_google = [line for _, line in lines(ordinary) if line != "DOMAIN-SUFFIX,deepmind.com"]
    actual_google = [line for _, line in lines((ROOT / "Google.list").read_text(encoding="utf-8-sig"))]
    require(expected_google == actual_google, "Review changes to ordinary Google rules against the pinned baseline")
    old_sections, old_groups, old_rules = parse_config(upstream[CONFIG])
    for section in ("General", "Host", "Proxy"):
        old = dict(old_sections[section])
        new = dict(sections[section])
        if section == "General":
            del old["update-url"], new["update-url"]
        require(new == old, f"[{section}] differs from baseline beyond the declared changes")
    old_youtube = "📹 油管视频"
    require(groups.keys() == (old_groups.keys() - {old_youtube}) | {"🇺🇸 美国手选"}, "Unexpected change in available groups")
    for name in old_groups.keys() - {AI, old_youtube, "🇺🇸 美国节点", "🌐 其他节点"}:
        require(groups[name] == old_groups[name], f"{name}: group changed from upstream baseline")

    def comparable(rule):
        value = rule.value.rsplit("/", 1)[-1] if rule.value.startswith((*SOURCE_URLS, RAW)) else rule.value
        return rule.kind, value, GOOGLE if rule.policy == old_youtube else rule.policy

    module_lines = set((ROOT / "modules/WebRTC.sgmodule").read_text(encoding="utf-8").splitlines())
    old_translate = {("DOMAIN", f"{host}.googleapis.com", old_youtube) for host in ("translate", "translate-pa")}
    expected = [comparable(r) for r in old_rules
                if f"{r.kind},{r.value},{r.policy}" not in module_lines
                and (r.kind, r.value, r.policy) not in old_translate
                and (r.kind, r.value, r.policy) != ("DOMAIN", "dm.wo.com.cn", "REJECT")]
    current = [comparable(r) for r in rules if not (r.policy == GOOGLE and r.kind in DOMAIN_TYPES)]
    require(current == expected, "Rule order outside the Google and opt-in exceptions changed")
    print(f"Baseline {revision[:10]}: five upstream lists, non-Gmail mail rules, settings and rule order verified.")


def check_public_drift(rules, live, public_commit, conflicts):
    """Compare live external rule overlaps against the reviewed, fixed public revision."""
    urls = [url for url in live if url.startswith(PUBLIC + "master/")]
    def pinned(url):
        return download(url.replace(PUBLIC + "master/", PUBLIC + public_commit + "/", 1))

    with ThreadPoolExecutor(max_workers=6) as pool:
        snapshot = dict(zip(urls, pool.map(pinned, urls)))
    if all(live[url] == snapshot[url] for url in urls):
        print("External lists match the reviewed public snapshot.")
        return
    known = rule_audit.check_domain_order(expand(rules, live | snapshot), report=False)
    new = sorted(conflicts - known)
    for kind, name, later, target, _, covering, first, chosen in new[:12]:
        print(f"New overlap: {kind},{name} ({later} -> {target}) covered by {covering} ({first} -> {chosen})")
    require(not new, f"{len(new)} new cross-policy overlaps since {public_commit[:10]}")
    print("Updated public lists introduced no new cross-policy domain overlaps.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download the external lists again")
    parser.add_argument("--published", action="store_true", help="check the public configs and versioned lists")
    parser.add_argument("--baseline", "--baseline-ref", nargs="?", const=UPSTREAM, metavar="REF",
                        help="compare to the pinned upstream commit, or supply an explicit revision")
    parser.add_argument("--google-reference", action="store_true", help="also compare the live v2fly Google AI list")
    parser.add_argument("--check-drift", action="store_true", help="check for new cross-policy overlap in external lists")
    parser.add_argument("--show-overlaps", action="store_true", help="print both sources for proven covered domain rules")
    parser.add_argument("--config", type=Path, default=ROOT / CONFIG)
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".git" / "rule-audit")
    args = parser.parse_args()
    build(check=True)
    config = args.config.read_text(encoding="utf-8-sig")
    require(config == (ROOT / ALIAS).read_text(encoding="utf-8-sig"), "Compatibility alias differs")
    version, public_commit = release_versions(config)
    version_url = RAW + f"refs/tags/{version}/"
    sections, groups, rules = parse_config(config)
    require(sections["General"].get("update-url") == OWN_URL + CONFIG, "Invalid subscription update URL")
    own_lists = {r.value for r in rules if r.kind in REMOTE_TYPES and r.value.startswith(RAW)}
    require(own_lists == {version_url + p.name for p in ROOT.glob("*.list")},
            "Every repository list must use the active release tag")
    ai_group = groups[AI]
    ai_default = ai_group[2].get("policy-select-name")
    require(ai_group[0] == "select" and ai_default == "🇺🇸 美国手选", "Invalid default AI group")
    manual = groups[ai_default]
    require(manual[0] == "select" and manual[2].get("policy-regex-filter") and not manual[1],
            "AI must select an individual node by default")
    for name, expected in {GOOGLE: "🇯🇵 日本节点", MAIL: "PROXY", DNS_BLOCK: "REJECT",
                           DOMESTIC: "DIRECT", "🍏 苹果服务": "DIRECT", "🏦 汇丰香港": "DIRECT",
                           "🏦 香港银行": "DIRECT", "📈 券商服务": "🇭🇰 香港节点"}.items():
        _, members, options = groups[name]
        require(options.get("policy-select-name", members[0]) == expected, f"{name}: default changed")
    rule_audit.check_settings(sections, groups)
    if args.baseline:
        check_baseline(args.baseline, sections, groups, rules)
    contents = load_lists(rules, args.refresh, args.cache_dir, args.published)
    if args.published:
        files = [(OWN_URL, CONFIG), (OWN_URL, ALIAS), (version_url, "modules/WebRTC.sgmodule")]
        files += [(version_url, f"releases/{p.name}") for p in sorted((ROOT / "releases").glob("*.conf"))]
        for base, name in files:
            download(base + name, expected=normalized((ROOT / name).read_bytes()))
        print("Public subscriptions, versioned release and optional module verified.")
    reference = None
    if args.google_reference:
        reference = download("https://raw.githubusercontent.com/v2fly/domain-list-community/master/data/google-deepmind")
        require("gemini.google.com" in reference, "Google AI reference returned an unexpected response")
        rule_audit.check_upstream_google(rules, download(SOURCE_URLS[0] + "Google.list"))
    rule_audit.check_google(rules, contents[version_url + "Google.list"], contents[version_url + "AI.list"], reference)
    expanded = expand(rules, contents)
    print(f"Structure: {len(groups)} policy groups and {len(expanded)} expanded rules checked.")
    rule_audit.check_domestic(sections, groups, expanded)
    conflicts = rule_audit.check_domain_order(expanded, args.show_overlaps)
    if args.check_drift:
        check_public_drift(rules, contents, public_commit, conflicts)
    check_routes(expanded)
    print("PASS: static rules and selected IP/port exceptions. Actual iOS connections require device logs.")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError, KeyError, re.error, subprocess.CalledProcessError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)
