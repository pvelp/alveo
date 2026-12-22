"""Frozen synthetic parcel pipeline. Only GOALS and snapshot(task) enter the author requests."""

COUNT = 6
SCOPE = {
    "T001": {
        "editable": ["decode.py", "receive.py"],
        "context": ["parcel.py", "test_receive.py"],
    },
    "T002": {
        "editable": ["zones.py", "pack.py"],
        "context": ["parcel.py", "test_pack.py"],
    },
}
GOALS = {
    "T001": (
        "Update decode.py and receive.py, keeping signatures and the Lot API. "
        "decode parses a string zone|sku|units, trimming ASCII whitespace on fields. "
        "Zone must be two ASCII letters. SKU must be 1-6 ASCII alphanumerics starting "
        "with a letter. Validate first and then normalize both to uppercase. Units must be "
        "1-999 in ASCII digits without leading zeros. Invalid lines including non-strings "
        "raise ValueError. receive consumes an iterable once using decode and returns "
        "a list of Lots. Sum duplicate normalized zone and SKU pairs in first-seen "
        "order, without an aggregate cap. Propagate invalid lines. Standard library only."
    ),
    "T002": (
        "Update zones.py and pack.py, keeping signatures and the Lot API. "
        "zones consumes valid Lots once into a dict of zone to list of Lots preserving "
        "first zone and within-zone arrival order. pack returns a list of nonempty "
        "tuples of Lot portions using zones. Fill each zone separately in that order. "
        "Fill each box greedily by units up to capacity, splitting lots as needed, "
        "never coalescing portions or mixing zones. Reject any capacity other than "
        "a positive plain int with ValueError even on empty input. Preserve inputs. "
        "Standard library only."
    ),
}
BASE = {
    "parcel.py": """from typing import NamedTuple

class Lot(NamedTuple):
    zone: str
    sku: str
    units: int  # positive, aggregates may exceed 999
""",
    "decode.py": """from parcel import Lot

def decode(line):
    zone, sku, units = line.split('|')
    return Lot(zone, sku, int(units))
""",
    "receive.py": """from decode import decode

def receive(lines):
    return [decode(line) for line in lines]
""",
    "zones.py": """def zones(lots):
    return {lot.zone: [lot] for lot in lots}
""",
    "pack.py": """from zones import zones

def pack(lots, capacity):
    return [tuple(items) for items in zones(lots).values()]
""",
    "test_receive.py": r"""import unittest
from parcel import Lot
from decode import decode
from receive import receive

class Receiving(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(decode(" us |a5 \t| 1"), Lot("US", "A5", 1))
        self.assertEqual(decode("en|Abc123|999"), Lot("EN", "ABC123", 999))

    def test_bad_line(self):
        for line in (None, 5, "a|b", "ab|cd|1|", "a|b|1", "abc|x|1", "ß|a|2"):
            with self.assertRaises(ValueError):
                decode(line)

    def test_bad_fields(self):
        for line in ("us|2a|1", "us|a12bcde|4", "us|é|1", "us|a-b|2", "us||1"):
            with self.assertRaises(ValueError):
                decode(line)

    def test_bad_units(self):
        for qty in ("0", "01", "1000", "+1", "-1", "1.5", "２", ""):
            with self.assertRaises(ValueError):
                decode("de|a|" + qty)

    def test_merge(self):
        rows = ["uk|a|999", "us|a|3", "uk|b|1", "UK|A|2"]
        self.assertEqual(receive(iter(rows)),
                         [Lot("UK","A",1001), Lot("US","A",3), Lot("UK","B",1)])

    def test_empty_and_invalid(self):
        self.assertEqual(receive([]), [])
        with self.assertRaises(ValueError):
            receive(["de|a|1", "fr|b|0"])
""",
    "test_pack.py": """import unittest
from parcel import Lot
from zones import zones
from pack import pack

class Packing(unittest.TestCase):
    def test_order(self):
        a,b,c = Lot("NZ","A",1), Lot("AU","B",2), Lot("NZ","C",3)
        self.assertEqual(list(zones(iter([a,b,c])).items()), [("NZ",[a,c]), ("AU",[b])])

    def test_split(self):
        a = Lot("US","A",5)
        self.assertEqual(pack([a], 2),
                         [(Lot("US","A",2),)] * 2 + [(Lot("US","A",1),)])

    def test_remainder(self):
        a,b,c = Lot("NZ","A",1), Lot("AU","B",2), Lot("NZ","C",3)
        rows = [a,b,c]
        self.assertEqual(pack(rows, 2),
                         [(a,Lot("NZ","C",1)), (Lot("NZ","C",2),), (b,)])
        self.assertEqual(rows, [a,b,c])

    def test_no_merge(self):
        item = Lot("US","X",2)
        self.assertEqual(pack(iter([item,item]), 4), [(item,item)])

    def test_invalid_capacity(self):
        for n in (False, True, 0, -1, 1.5, None, "3"):
            with self.assertRaises(ValueError):
                pack([], n)

    def test_empty(self):
        self.assertEqual(pack(iter([]), 3), [])
""",
}


def snapshot(task: str) -> dict[str, str]:
    return {name: BASE[name] for paths in SCOPE[task].values() for name in paths}


HIDDEN = {
    "test_hidden.py": r"""import unittest
from parcel import Lot
from receive import receive
from pack import pack

class Pipeline(unittest.TestCase):
    def test_interleaving(self):
        rows = ["fr|a|1", "DE|c|2", "FR|B|4", "fr | A |1", "de|d|3"]
        boxes = pack(iter(receive(iter(rows))), 3)
        self.assertEqual(boxes, [
            (Lot("FR","A",2),Lot("FR","B",1)), (Lot("FR","B",3),),
            (Lot("DE","C",2),Lot("DE","D",1)), (Lot("DE","D",2),)])
        for box in boxes:
            self.assertTrue(all(type(lot) is Lot for lot in box))

    def test_encodings(self):
        for line in ("ſa|A|2", "aa|ß|4", "aa|A|2_0", "\u00a0aa|B|1", b"AA|C|3"):
            with self.assertRaises(ValueError):
                pack(receive(["nl|B|1", line]), 5)

    def test_large(self):
        lots = receive("il|T|997" for _ in range(5))
        self.assertEqual(pack(lots, 997), [(Lot("IL","T",997),)] * 5)

    def test_one(self):
        lots = receive(["Za|xyz789|2", "uk|G|1", "ZA|xyz789|2"])
        self.assertEqual(pack(lots,1), [(Lot("ZA","XYZ789",1),)]*4 + [(Lot("UK","G",1),)])

    def test_mixed(self):
        lots = receive(["it|a|2", "it|z|2", "it|c|6"])
        self.assertEqual(pack(lots,5), [
            (Lot("IT","A",2), Lot("IT","Z",2), Lot("IT","C",1)), (Lot("IT","C",5),)])

    def test_capacity_type(self):
        class Count(int):
            pass
        for n in (Count(3), 0.9):
            with self.assertRaises(ValueError):
                pack(receive(["ca|Q|3"]), n)
""",
}
REFERENCE = {
    "decode.py": r"""import re
from parcel import Lot

def decode(line):
    if not isinstance(line, str):
        raise ValueError()
    fields = [s.strip(" \t\r\n\v\f") for s in line.split("|")]
    zone, sku, units = fields
    if not (re.fullmatch("[a-zA-Z]{2}", zone)
            and re.fullmatch("[a-zA-Z][a-zA-Z0-9]{0,5}", sku)
            and re.fullmatch("[1-9][0-9]{0,2}", units)):
        raise ValueError()
    return Lot(zone.upper(), sku.upper(), int(units))
""",
    "receive.py": """from decode import decode
from parcel import Lot

def receive(lines):
    counts = {}
    for line in lines:
        zone, sku, count = decode(line)
        key = (zone, sku)
        counts[key] = counts.get(key, 0) + count
    return [Lot(*k, count) for k, count in counts.items()]
""",
    "zones.py": """def zones(lots):
    buckets = {}
    for lot in lots:
        buckets.setdefault(lot.zone, []).append(lot)
    return buckets
""",
    "pack.py": """from zones import zones
from parcel import Lot

def pack(lots, capacity):
    if type(capacity) is not int or capacity <= 0:
        raise ValueError()
    result = []
    for group in zones(lots).values():
        parts = []
        free = capacity
        for zone, sku, quantity in group:
            while quantity:
                n = min(free, quantity)
                parts.append(Lot(zone, sku, n))
                quantity -= n
                free -= n
                if not free:
                    result.append(tuple(parts))
                    parts = []
                    free = capacity
        if parts:
            result.append(tuple(parts))
    return result
""",
}
