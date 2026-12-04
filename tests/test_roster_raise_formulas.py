import unittest

from tools.field_management import roster_raise as rr


class RaiseHoursFormulaTest(unittest.TestCase):
    def test_same_year_month_column(self):
        f = rr.raise_hours_formula(3, "ROSTER26", "202611")
        self.assertIn('IMPORTRANGE("ROSTER26","2026排班統計表!$B:$Z"),13,FALSE)', f)
        self.assertIn('IFERROR(VALUE(h&""),0)', f)
        self.assertNotIn('""))', f.split("VALUE")[0])

    def test_new_year_resets_to_january_of_new_file(self):
        f = rr.raise_hours_formula(5, "ROSTER27", "202701")
        self.assertIn('IMPORTRANGE("ROSTER27","2027排班統計表!$B:$Z"),3,FALSE)', f)
        self.assertIn("$B5", f)

    def test_december(self):
        self.assertIn(",14,FALSE)", rr.raise_hours_formula(3, "X", "202612"))


class HardenCompareTest(unittest.TestCase):
    O = '=ifna(if(OR(C3="5星",C3="4星",C3="3星"),if(N3>=190,4560,if(N3>=160,3840,if(N3>=140,3360,if(N3>=115,2760,"")))),""),"")'
    AA = "=X3+IF(W3=0,10,IF(W3<=2,20,30))+IF(N3>=130,IF(W3<=2,35,45),IF(N3>=100,IF(W3<=2,25,35),0))"

    def test_o_column(self):
        out = rr.harden_hours_compare(self.O)
        self.assertNotIn("(N3>=", out)
        self.assertEqual(out.count("N(N3)>="), 4)

    def test_aa_column_keeps_w(self):
        out = rr.harden_hours_compare(self.AA)
        self.assertIn("IF(N(N3)>=130", out)
        self.assertIn("IF(W3=0", out)

    def test_idempotent(self):
        once = rr.harden_hours_compare(self.O)
        self.assertEqual(rr.harden_hours_compare(once), once)

    def test_non_formula_untouched(self):
        self.assertEqual(rr.harden_hours_compare(4560), 4560)
        self.assertEqual(rr.harden_hours_compare("N3>=1"), "N3>=1")

    def test_other_refs_untouched(self):
        self.assertEqual(rr.harden_hours_compare("=AN3>=1"), "=AN3>=1")
        self.assertEqual(rr.harden_hours_compare("=AA3"), "=AA3")


class ReplaceIdsTest(unittest.TestCase):
    def test_replace(self):
        f = '=IFERROR(VLOOKUP($B3,IMPORTRANGE("SAL26","場次和時數!$A:$C"),2,FALSE),0)'
        self.assertIn('"SAL27"', rr.replace_file_ids(f, {"SAL26": "SAL27"}))
        self.assertEqual(rr.replace_file_ids(f, {"SAL26": "SAL26"}), f)

    def test_self_importrange_to_direct(self):
        f = '=IFERROR(\n  VLOOKUP(\n    $B3,\n    IMPORTRANGE("SAL","場次和時數!$A:$C"),\n    2,\n    FALSE\n  ),\n0)'
        out = rr.direct_self_refs(f, "SAL")
        self.assertIn("'場次和時數'!$A:$C", out)
        self.assertNotIn("IMPORTRANGE", out)
        other = '=IMPORTRANGE("OTHER","x!A:B")'
        self.assertEqual(rr.direct_self_refs(other, "SAL"), other)

    def test_col_helpers(self):
        self.assertEqual(rr._col_index("AF"), 31)
        self.assertEqual(rr._col_letter(31), "AF")
        self.assertEqual(rr._col_letter(rr._col_index("N")), "N")


if __name__ == "__main__":
    unittest.main()
