"""Generate the compatibility copy, list counts and the versioned subscription."""

import argparse
from collections import Counter
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
RAW = "https://raw.githubusercontent.com/niansi1/Shadowrocket-Rules/"
PUBLIC = "https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/"
VERSION_PATTERN = r"v\d{4}\.\d{2}\.\d{2}(?:\.\d+)?"
COUNT_TYPES = ("DOMAIN", "DOMAIN-KEYWORD", "DOMAIN-SUFFIX", "IP-CIDR", "USER-AGENT")


def read(name):
    return (ROOT / name).read_text(encoding="utf-8-sig")


def release_versions(config):
    version = re.search(r"^# 版本 (" + VERSION_PATTERN + r")$", config, re.M)
    public = re.search(r"^# blackmatrix7 快照 ([a-f0-9]{40})$", config, re.M)
    if not version or not public:
        raise ValueError("Missing release version or blackmatrix7 snapshot in Shadowrocket.conf")
    return version[1], public[1]


def counted_list(text):
    counts = Counter(line.split(",", 1)[0] for line in text.splitlines()
                     if line.strip() and not line.lstrip().startswith(("#", ";")))
    extra = sorted(counts.keys() - set(COUNT_TYPES))
    header = "\n".join(f"# {kind}: {counts[kind]}" for kind in (*COUNT_TYPES, *extra))
    header += f"\n# TOTAL: {sum(counts.values())}"
    updated, replacements = re.subn(r"^# DOMAIN:.*?^# TOTAL: [0-9]+$", header, text,
                                     flags=re.MULTILINE | re.DOTALL)
    if replacements != 1:
        raise ValueError("Expected one metadata block from DOMAIN to TOTAL")
    return updated


def release_config(config, version, upstream_commit):
    """Freeze update-url and every rule source, so a rollback survives a refresh."""
    base = RAW + f"refs/tags/{version}/"
    own_update = base + f"releases/{version}.conf"
    config = config.replace("update-url = " + RAW + "main/Shadowrocket.conf",
                            "update-url = " + own_update)
    config = config.replace(RAW + "main/", base)
    return config.replace(PUBLIC + "master/", PUBLIC + upstream_commit + "/")


def build(check):
    config = read("Shadowrocket.conf")
    version, public = release_versions(config)
    outputs = {
        "HB-Shadowrocket.conf": config,
        f"releases/{version}.conf": release_config(config, version, public),
        "Apple.list": counted_list(read("Apple.list")),
        "Google.list": counted_list(read("Google.list")),
    }
    for name, expected in outputs.items():
        path = ROOT / name
        if path.exists() and read(name) == expected:
            continue
        if check:
            raise ValueError(f"{name} is stale. Run python scripts/build_config.py")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(expected, encoding="utf-8", newline="\n")
        print("Updated", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify generated files without writing")
    try:
        build(parser.parse_args().check)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
