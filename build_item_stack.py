"""build_item_stack.py - which items can NOT share a convoy slot (item_stack.json).

    python build_item_stack.py <path to your dumped romfs folder>      (or set FEFW_ROM)

The convoy keeps a stackable item (materials, books...) in one slot with a
quantity, but gear takes a slot of its own for every copy, each with quantity 1.
Measured on 28 game-written convoys (issue #38): every item with 耐久 (uses) >= 2
(weapons, tomes, vulneraries, antitoxin, concoctions) and every shield (種類 13 /
用途 26) only ever appeared one-per-slot; the only stacks of such items sat in a
Route_* slot an editor had written.  Items with 耐久 0 or 1 outside the weapon
classes (種類 0-7: swords ... tomes, staves, monster attacks) appeared as one
stack.  Tomes and staves that have 耐久 0/1 follow the weapon classes: they are
gear, and the issue reports each tome using its own slot.

Later saves showed the rule is wider: elixirs, manuals, waters, crates and spell
tomes (耐久 1) and all equipment (種類 13) also take one slot per copy in
game-written convoys.  Only items with 耐久 0 (materials, gifts, coins...) stack.
The slots the game fills with gear are still the ones measured first, so those
items are listed apart.

Writes item_stack.json: {"single": [ids that take one slot per copy],
"gear_slots": [ids whose own slot may hold any gear]}.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROM = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("FEFW_ROM", "")

U64 = lambda d, o: struct.unpack_from("<Q", d, o)[0]   # noqa: E731
I32 = lambda d, o: struct.unpack_from("<i", d, o)[0]   # noqa: E731
U16 = lambda d, o: struct.unpack_from("<H", d, o)[0]   # noqa: E731


def _str(d, ptr):
    if not ptr:
        return ""
    i = 32 + ptr
    j = d.find(b"\0", i)
    return d[i:j].decode("utf-8", "replace")


def rows_of(d: bytes):
    """Yield (row key, {field: u8 or string value}) for the first sheet of a GameData table."""
    fields, i = {}, 32
    while i + 32 <= len(d):
        np_, tp = U64(d, i), U64(d, i + 8)
        size, off = I32(d, i + 24), I32(d, i + 28)
        if not np_ or not tp or not 0 < size <= 4096:
            break
        fields.setdefault(_str(d, np_), (_str(d, tp), size, off))
        i += 32
    rec = (max(o + s for _t, s, o in fields.values()) + 7) & ~7
    idx = 0
    while i + rec <= len(d) and U64(d, i) == 0 and U16(d, i + 16) == idx:
        yield _str(d, U64(d, i + 8)), {
            n: _str(d, U64(d, i + o)) if t == "string" else d[i + o]
            for n, (t, s, o) in fields.items() if t in ("u8", "b8", "string")}
        i += rec
        idx += 1


def fnv1_64_low32(text: str) -> int:
    x = 0xCBF29CE484222325
    for c in text.encode("utf-8"):
        x = (x * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
        x ^= c
    return x & 0xFFFFFFFF


def main() -> int:
    base = os.path.join(ROM, "GameData")
    if not os.path.isfile(os.path.join(base, "Item.bin")):
        print("usage: python build_item_stack.py <path to your dumped romfs folder>\n"
              "       (or set FEFW_ROM to it)")
        return 2
    single, gear_slots = set(), set()
    for fn in ("Item.bin", "Item_P0.bin", "Item_P1.bin"):
        path = os.path.join(base, fn)
        if not os.path.isfile(path):
            continue
        for key, row in rows_of(open(path, "rb").read()):
            uses, kind = row.get("耐久", 0), row.get("種類", 99)
            if uses >= 1 or kind <= 7 or kind == 13:
                single.add(fnv1_64_low32(key))
            if uses >= 2 or kind <= 7 or (kind == 13 and row.get("用途") == 26):
                gear_slots.add(fnv1_64_low32(key))
    out = {"single": sorted("%08x" % h for h in single),
           "gear_slots": sorted("%08x" % h for h in gear_slots)}
    try:  # keep the hand-kept list of reported one-per-slot consumables
        with open(os.path.join(HERE, "item_stack.json"), encoding="utf8") as fh:
            reported = json.load(fh).get("reported_single")
        if reported:
            out["reported_single"] = reported
    except (OSError, ValueError):
        pass
    with open(os.path.join(HERE, "item_stack.json"), "w", encoding="utf8") as fh:
        json.dump(out, fh, indent=0)
    print(f"{len(single)} items take a slot of their own -> item_stack.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
