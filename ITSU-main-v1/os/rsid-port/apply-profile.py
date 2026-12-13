#!/usr/bin/env python3
"""Apply KEY=VALUE lines from a profile to the app's config.py.

usage: apply-profile.py <config.py> <profile>
Values must be Python literals on one line. Safe to re-run.
"""
import ast
import re
import sys


def read_profile(profile):
    want = {}
    for n, line in enumerate(open(profile), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, val = (part.strip() for part in line.partition("="))
        if not sep or not re.fullmatch(r"[A-Z_][A-Z0-9_]*", key):
            sys.exit(f"{profile}:{n}: expected KEY=VALUE, got {line!r}")
        try:
            ast.literal_eval(val)
        except (ValueError, SyntaxError):
            sys.exit(f"{profile}:{n}: {key} value is not a Python literal: {val!r}")
        want[key] = val
    return want


def main(path, profile):
    src = open(path).read()
    for key, val in read_profile(profile).items():
        m = re.search(rf"^({key}\s*=\s*)([^#\n]*?)(\s*(#.*)?)$", src, re.M)
        if not m:
            sys.exit(f"{key} not found in {path}")
        old = m.group(2).strip()
        print(f"{key}: {val} (already)" if old == val else f"{key}: {old} -> {val}")
        src = src[:m.start(2)] + val + src[m.end(2):]
    open(path, "w").write(src)


if len(sys.argv) != 3:
    sys.exit(__doc__)
main(sys.argv[1], sys.argv[2])
