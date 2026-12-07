"""bench/park_reuse_scan.py on log lines: #1503's order is counted, other orders and parks without reuse are not."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench"))
import park_reuse_scan as P  # noqa: E402

RESTORE = "strata serve: conversation cache: restored 114705 tokens (live) in 40.1 ms; parked=7"
GIVEBACK = "strata batch: slot 0 gave back 37564 tokens of this conversation (all it holds) in 60.2 ms"
PARK = "strata serve: conversation cache: parked 37663 tokens in 300.0 ms; parked=8 reused_kv_bytes={}"


class Scan(unittest.TestCase):
    def test_the_order_of_1503(self):
        counts, reused, suspect = P.scan([RESTORE, GIVEBACK, PARK.format(573372672)])
        self.assertEqual((counts["restore"], counts["giveback"], counts["park"]), (1, 1, 1))
        self.assertEqual(suspect, 1)
        self.assertEqual(reused, [(3, 573372672, "restore", True)])

    def test_a_reuse_right_after_a_restore_is_not_the_fault(self):
        self.assertEqual(P.scan([RESTORE, PARK.format(1000)])[2], 0)

    def test_a_park_without_reuse_is_not_counted(self):
        counts, reused, suspect = P.scan([RESTORE, GIVEBACK, PARK.format(0)])
        self.assertEqual((reused, suspect), ([], 0))

    def test_a_give_back_after_another_park_is_not_after_a_restore(self):
        self.assertEqual(P.scan([RESTORE, PARK.format(0), GIVEBACK, PARK.format(1000)])[2], 0)


if __name__ == "__main__":
    unittest.main()
