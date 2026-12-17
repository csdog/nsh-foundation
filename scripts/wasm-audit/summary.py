"""Group demangled audit-wasm map output by first crate in the symbol."""
from collections import Counter
import re
import sys


def group(symbol):
    match = re.search(r"(\w+)\[[a-f0-9]+\]", symbol)
    if not match:
        return symbol if symbol in ("ambiguous", "unmatched", "?") else "other symbols"
    crate = match[1]
    if crate in {"core", "alloc", "std", "hashbrown"}:
        return "Rust std/core/alloc/hashbrown"
    if crate.startswith("regex"):
        return "regex family"
    if crate == "docs":
        path = symbol[match.end():]
        for part in ("::blocks::", "::docs::charts::"):
            if path.startswith(part):
                return crate + part[:-2]
    return crate


sizes = Counter()
largest = []
for line in sys.stdin:
    size, symbol = line.rstrip().split(" ", 1)
    bucket = group(symbol)
    sizes[bucket] += int(size)
    if bucket not in ("ambiguous", "unmatched", "?"):
        largest.append((int(size), symbol))

print("Function body bytes", sum(sizes.values()))
for key, size in sizes.most_common():
    print(size, key)
print("Largest unique matches")
for size, name in sorted(largest, reverse=True)[:15]:
    print(size, name[:180])
