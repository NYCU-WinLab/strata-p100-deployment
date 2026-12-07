"""bench/vmad_alias_check.py on SASS text: a clean chain, the register sharing of #4274, and what it cannot follow."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench"))
import vmad_alias_check as V  # noqa: E402

CLEAN = """\
        Function : k_clean
        /*0010*/              @!P2 VMAD.S8.S8 R44, R23.reuse, R41.reuse, RZ ;
        /*0020*/              @!P2 VMAD.S8.S8 R44, R23.B1.reuse, R41.B1.reuse, R44 ;
        /*0030*/              @!P2 VMAD.S8.S8 R44, R23.B2, R41.B2, R44 ;
        /*0040*/              @!P2 VMAD.S8.S8 R41, R23.B3, R41.B3, R44 ;
""".splitlines()

# the accumulator shares R4 with the a operand: the first vmad overwrites R4 before the next three read it
ALIASED = """\
        Function : k_aliased
        /*0010*/              VMAD.S8.S8 R4, R4.reuse, R5.reuse, R6 ;
        /*0020*/              VMAD.S8.S8 R4, R4.B1, R5.B1, R4 ;
        /*0030*/              VMAD.S8.S8 R4, R4.B2, R5.B2, R4 ;
        /*0040*/              VMAD.S8.S8 R4, R4.B3, R5.B3, R4 ;
""".splitlines()


class Check(unittest.TestCase):
    def test_a_clean_chain(self):
        self.assertEqual(V.check(CLEAN), {"vmad": 4, "links": 3, "aliased": 0, "unparsed": 0, "unfollowed": 0})

    def test_the_register_sharing_of_4274(self):
        self.assertEqual(V.check(ALIASED)["aliased"], 3)

    def test_sharing_with_the_b_operand(self):
        lines = [l.replace("R5", "R9").replace("R4, R4", "R4, R7") for l in ALIASED]
        lines = [l.replace("R7.B1, R9.B1", "R7.B1, R4.B1") for l in lines]
        self.assertEqual(V.check(lines)["aliased"], 1)

    def test_a_chain_under_another_predicate_is_not_followed(self):
        lines = CLEAN[:2] + [l.replace("@!P2", "@P3") for l in CLEAN[2:]]
        n = V.check(lines)
        self.assertGreater(n["unfollowed"], 0)
        self.assertNotEqual(V.report("x", n), True)

    def test_chains_do_not_cross_functions(self):
        n = V.check(CLEAN[:3] + ["        Function : k_other"] + CLEAN[3:])
        self.assertEqual((n["links"], n["unfollowed"]), (2, 1))   # B0->B1 and B2->B3; B1 has no B2 in its function

    def test_an_unparsed_vmad_is_counted(self):
        n = V.check(CLEAN + ["        /*0050*/  VMAD.U8.U8 R1, R2, R3, R1 ;"])
        self.assertEqual(n["unparsed"], 1)

    def test_no_vmad_is_not_ok(self):
        self.assertFalse(V.report("x", V.check(["        Function : k_none"])))


if __name__ == "__main__":
    unittest.main()
