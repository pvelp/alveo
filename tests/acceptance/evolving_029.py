"""Three cumulative requests against the working 026 parcel fixture."""

from multifile_026 import REFERENCE

HEADER = """import unittest
from parcel import Lot
from receive import receive
from pack import pack

class Update(unittest.TestCase):
"""


def revisions():
    """Yield new tests, a reference change and a deliberately regressed module."""
    # A partner requires a colon delimiter, selected explicitly at ingestion.
    decode = (
        REFERENCE["decode.py"]
        .replace("decode(line)", 'decode(line, delimiter="|")')
        .replace('line.split("|")', "line.split(delimiter)")
    )
    receive = (
        REFERENCE["receive.py"]
        .replace("receive(lines)", "receive(lines, *, partner=False)")
        .replace("decode(line)", 'decode(line, ":" if partner else "|")')
    )
    yield (
        {
            "test_partner.py": HEADER
            + """
    def test_import(self):
        rows = iter(["nl:xy:2", "NL:XY:1"])
        self.assertEqual(receive(rows, partner=True), [Lot("NL","XY",3)])

    def test_partner_rejects_legacy(self):
        with self.assertRaises(ValueError):
            receive(["NL|X|2"], partner=True)
"""
        },
        {"decode.py": decode, "receive.py": receive},
        {"receive.py": receive.replace('":" if partner else "|"', '":"')},
    )
    # Merge zone aliases before aggregation and apply individual zone limits.
    routing = """def route(zone, aliases):
    if aliases is None:
        return zone
    return aliases.get(zone, zone)
"""
    receive = "from routing import route\n" + receive.replace(
        "partner=False", "partner=False, aliases=None"
    ).replace("key = (zone, sku)", "key = (route(zone, aliases), sku)")
    pack = (
        REFERENCE["pack.py"]
        .replace("pack(lots, capacity)", "pack(lots, capacity, *, limits=None)")
        .replace(
            "    result = []",
            """    limits = {} if limits is None else limits
    if any(type(n) is not int or n <= 0 for n in limits.values()):
        raise ValueError()
    result = []""",
        )
        .replace("free = capacity", "free = limits.get(group[0].zone, capacity)")
    )
    yield (
        {
            "test_routes.py": HEADER
            + """
    def test_merge(self):
        rows = ["nl:x:4","be:x:3"]
        lots = receive(rows, partner=True, aliases={"BE":"NL"})
        self.assertEqual(lots, [Lot("NL","X",7)])
        self.assertEqual([box[0].units for box in pack(lots,8,limits={"NL":3})], [3,3,1])

    def test_validation(self):
        with self.assertRaises(ValueError):
            pack([], 1, limits={"NL":True})

    def test_default(self):
        lots = receive(["NL|X|2","US|A|2"])
        self.assertEqual(len(pack(lots, 2, limits={"US":1})), 3)
"""
        },
        {"routing.py": routing, "receive.py": receive, "pack.py": pack},
        {"pack.py": pack.replace("type(n) is not int", "not isinstance(n, int)")},
    )
    # A carrier withdraws a route. Exclude it after alias resolution, even for
    # already imported stock. Malformed input must still fail validation.
    receive = receive.replace("aliases=None", "aliases=None, blocked=()").replace(
        "        counts[key]",
        "        if key[0] in blocked:\n            continue\n        counts[key]",
    )
    pack = pack.replace("limits=None", "limits=None, blocked=()").replace(
        "        parts = []\n        free",
        "        if group[0].zone in blocked:\n            continue\n"
        "        parts = []\n        free",
    )
    yield (
        {
            "test_withdrawal.py": HEADER
            + """
    def test_alias(self):
        rows = ["BE:x:2", "uk:y:4"]
        lots = receive(rows, partner=True, aliases={"BE":"NL"}, blocked={"NL"})
        self.assertEqual(lots, [Lot("UK","Y",4)])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            receive(["NL|X|000"], blocked={"NL"})

    def test_previous_stock(self):
        lots = receive(["NL|X|2","US|A|2"])
        self.assertEqual(pack(lots, 5, blocked={"NL"}), [(Lot("US","A",2),)])
"""
        },
        {"receive.py": receive, "pack.py": pack},
        {"receive.py": receive.replace("if key[0] in blocked", "if zone in blocked")},
    )
