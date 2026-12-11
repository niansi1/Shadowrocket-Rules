"""Checks for first-match routing and the features used by this subscription."""

from collections import Counter
from fnmatch import fnmatchcase
import ipaddress
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
WEBRTC = "🛡️ WebRTC 防泄露"
DOMESTIC = "🔒 国内服务"
GOOGLE = "🔍 谷歌服务"
# Keys supported by this configuration's validator. Review new app options here.
GENERAL_KEYS = set("""
update-url bypass-system skip-proxy tun-excluded-routes dns-server fallback-dns-server
ipv6 prefer-ipv6 always-real-ip dns-fallback-system dns-direct-system icmp-auto-reply
always-reject-url-rewrite private-ip-answer dns-direct-fallback-proxy
udp-policy-not-supported-behaviour hijack-dns block-quic
""".split())


def check(condition, message):
    if not condition:
        raise ValueError(message)


def check_settings(sections, groups):
    unknown = sections["General"].keys() - GENERAL_KEYS
    check(not unknown, f"Unrecognized [General] keys: {sorted(unknown)}")
    usa = groups["🇺🇸 美国手选"][2]["policy-regex-filter"]
    auto = groups["🇺🇸 美国节点"][2]["policy-regex-filter"]
    other = groups["🌐 其他节点"][2]["policy-regex-filter"]
    check(usa == auto, "The manual and automatic US groups must use the same filter")
    # Only the Other group uses the negative lookahead from the upstream configuration.
    check("(?" not in usa and "(?" not in other.replace("(?!", ""),
          "Region filters must use plain groups, except for the Other group's negative lookahead")
    cases = json.loads((ROOT / "scripts/us_node_cases.json").read_text(encoding="utf-8"))
    for category, expected in (("include", True), ("exclude", False)):
        for label in cases[category]:
            check(bool(re.search(usa, label)) == expected and bool(re.search(other, label)) != expected,
                  f"US/other filters misclassified {label}")

    rewrite_hosts = {"g.cn", "www.g.cn", "google.cn", "www.google.cn"}
    hosts = {h.strip().lower() for h in sections["MITM"]["hostname"].split(",")}
    check(hosts == rewrite_hosts, f"MITM hosts must match the four Google redirect hosts: {hosts}")
    rewrites = sections["URL Rewrite"]
    for host in rewrite_hosts:
        for scheme in ("http", "https"):
            for suffix in ("", "/", ":443/search?q=1", "?q=1"):
                url = f"{scheme}://{host.upper()}{suffix}"
                matches = [target for pattern, target in rewrites.items() if re.search(pattern, url)]
                check(matches == [["https://www.google.com", "302"]], f"Invalid redirect for {url}")
    for host in ("g.cn.evil.example", "googleXcn", "wwwXg.cn", "g.cn@unrelated.example",
                 "www.google.com", "foo.google.cn", "google.cn.invalid"):
        for scheme in ("http", "https"):
            check(not any(re.search(pattern, f"{scheme}://{host}/") for pattern in rewrites),
                  f"Rewrite matched an unrelated host: {host}")


def upstream_google_sections(text):
    """Google Voice is the first ordinary host after LingJingMaster's legacy AI block."""
    before, marker, tail = text.partition("# > Google AI (from AI.list)")
    block, voice, rest = tail.partition("DOMAIN,voice.telephony.goog\n")
    check(marker and voice, "Upstream Google.list layout changed. Review its AI and Voice entries.")
    return block, before + voice + rest


def check_upstream_google(rules, text):
    block, ordinary = upstream_google_sections(text)
    names = {r.value for r in rules if r.kind in {"DOMAIN", "DOMAIN-SUFFIX"} and r.policy == GOOGLE}
    for line in block.splitlines():
        if line and not line.startswith("#"):
            kind, name = line.split(",", 1)
            check(name in names, f"Upstream Google.list has a new AI endpoint: {name}")
            if kind == "DOMAIN-KEYWORD":
                check(name + ".com" in names, f"Review the explicit replacements for {name}")
    return ordinary


def check_google(rules, google_list, ai_list, reference=None):
    explicit = {(r.kind, r.value) for r in rules if r.policy == GOOGLE and r.kind.startswith("DOMAIN")}
    google_ai_names = {name for _, name in explicit}
    check("# > Google AI" not in google_list, "The legacy Google AI block returned to Google.list")
    for line in google_list.splitlines():
        if line.startswith("DOMAIN"):
            kind, value = line.split(",", 2)[:2]
            check(value not in google_ai_names, f"Google AI domain also listed in Google.list: {value}")
            if kind == "DOMAIN-KEYWORD":
                check(value in {"appspot", "blogspot", "gmail", "google", "recaptcha"},
                      f"Review new Google keyword: {value}")
    for line in ai_list.splitlines():
        if not line or line.startswith("#"):
            continue
        kind, value = line.split(",", 2)[:2]
        if kind.startswith("DOMAIN"):
            check(kind != "DOMAIN-KEYWORD", f"Shared keyword in AI.list: {value}")
            check(value not in google_ai_names, f"Google AI rule has two owners: {value}")
    if reference:
        for line in reference.splitlines():
            line = line.partition("#")[0].strip()
            if line:
                expected = ("DOMAIN", line[5:]) if line.startswith("full:") else ("DOMAIN-SUFFIX", line)
                check(expected in explicit, f"Review Google AI reference entry: {line}")


def source_name(rule):
    return rule.source.rsplit(":", 1)[0].rsplit("/", 1)[-1]


def check_domain_order(rules, show_all=False, report=True):
    """Prove complete coverage for exact names/suffixes and identical other patterns."""
    seen, suffixes, keywords, wildcards = {}, {}, {}, {}
    summary = Counter()
    conflicts = set()
    critical_sources = {"Shadowrocket.conf", "AI.list"}
    for rule in rules:
        kind, name = rule.kind, rule.value.lower()
        if not kind.startswith("DOMAIN"):
            continue
        key = (kind, name)
        earlier = seen.get(key)
        if earlier is None and kind in {"DOMAIN", "DOMAIN-SUFFIX"}:
            labels = name.split(".")
            for index in range(len(labels)):
                earlier = suffixes.get(".".join(labels[index:]))
                if earlier:
                    break
            if earlier is None:
                earlier = next((r for word, r in keywords.items() if word in name), None)
            if earlier is None and kind == "DOMAIN":
                earlier = next((r for pattern, r in wildcards.items() if fnmatchcase(name, pattern)), None)
        if earlier:
            critical = source_name(rule) in critical_sources
            duplicate = source_name(rule) == source_name(earlier) and key == (earlier.kind, earlier.value.lower())
            if critical or (duplicate and "/niansi1/" in rule.source):
                raise ValueError(f"Unreachable rule {kind},{name} at {rule.source}, covered by {earlier.source}")
            relation = "same policy" if earlier.policy == rule.policy else "different policies"
            summary[relation] += 1
            if earlier.policy != rule.policy:
                conflicts.add((kind, name, source_name(rule), rule.policy, earlier.kind,
                               earlier.value, source_name(earlier), earlier.policy))
            if show_all:
                print(f"Covered {rule.source} ({rule.policy}) by {earlier.source} ({earlier.policy}): {name}")
        seen.setdefault(key, rule)
        if kind == "DOMAIN-SUFFIX":
            suffixes.setdefault(name, rule)
        elif kind == "DOMAIN-KEYWORD":
            keywords.setdefault(name, rule)
        elif kind == "DOMAIN-WILDCARD":
            wildcards.setdefault(name, rule)
    if report:
        print(f"Covered domain rules in secondary lists: {dict(summary)}. Use --show-overlaps for details.")
    return conflicts


def check_domestic(sections, groups, rules):
    real = {x.strip() for x in sections["General"]["always-real-ip"].split(",")}
    check({"localhost.weixin.qq.com", "dns.weixin.qq.com", "dns.weixin.qq.com.cn",
           "multimedia.nt.qq.com.cn", "qpic.cn", "*.qpic.cn", "qlogo.cn", "*.qlogo.cn"} <= real,
          "Missing a WeChat/QQ real-IP exception")
    networks = [(ipaddress.ip_network(r.value, strict=False), r) for r in rules
                if r.kind in {"IP-CIDR", "IP-CIDR6"}]
    for address in ("119.29.29.98", "119.29.29.99"):
        ip = ipaddress.ip_address(address)
        first = next((r for net, r in networks if ip in net), None)
        check(first and first.policy == DOMESTIC, f"First IP rule for {ip} must use the domestic group")
    check(all("(PROTOCOL,UDP)" not in r.value and r.policy != WEBRTC for r in rules if
              source_name(r) == "Shadowrocket.conf"), "The default subscription must not gate WebRTC ports")
    check(groups[WEBRTC][2]["policy-select-name"] == "REJECT", "Invalid optional WebRTC group default")
    ports = ("3478", "5349", "19302-19309")
    expected = [f"AND,((PROTOCOL,UDP),(DST-PORT,{port}),(GEOIP,CN)),{DOMESTIC}" for port in ports]
    expected += [f"AND,((PROTOCOL,UDP),(DST-PORT,{port})),{WEBRTC}" for port in ports]
    module = (ROOT / "modules/WebRTC.sgmodule").read_text(encoding="utf-8-sig")
    active = [line.strip() for line in module.splitlines() if line.strip() and not line.startswith("#")]
    check(active == ["[Rule]", *expected], "Optional WebRTC rules must exempt mainland traffic first")
