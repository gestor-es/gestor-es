"""Sede import files: positions and encodings from the AEAT «diseños de registro». Run: python3 -m unittest tests.test_sede -v"""
import hashlib
import tempfile
import unittest
from pathlib import Path

from gestor import db, i18n, sede, tax
from gestor.mcp import Gestor
from gestor.web import make_app, next_step
from scripts import dr_extract
from tests.test_sources import get
from tests.test_tax import client, expense, invoice, setup


def at(rec: str, pos: int, length: int = 17) -> str:
    return rec[pos - 1:pos - 1 + length]


def forms(con, s, modelo):
    return {f["period"]: f for _, fs in tax.forms(con, s, 2026) for f in fs if f["modelo"] == modelo}


class SpecTest(unittest.TestCase):
    def test_pages_are_contiguous_and_match_declared_length(self):
        for name in ("130", "303-2026", "303-2027", "151-2023"):
            for page, p in sede.spec(name)["pages"].items():
                pos = 1
                for f in sorted(p["fields"], key=lambda x: x["pos"]):
                    self.assertEqual(f["pos"], pos, f"{name} {page}: hueco antes de {f['pos']}")
                    pos += f["len"]
                if p["declared_length"]:
                    self.assertEqual(pos - 1, p["declared_length"], f"{name} {page}")

    def test_box_numbers_match_the_extractor(self):
        for name in ("130", "303-2026", "303-2027", "151-2023"):
            for page, p in sede.spec(name)["pages"].items():
                for f in p["fields"]:
                    self.assertEqual(dr_extract.box(f["desc"]), f["box"], f"{name} {page} {f['pos']}")

    def test_303_has_each_casilla_once_per_page(self):
        for year in sede.DR303_YEARS:
            for page, p in sede.spec(f"303-{year}")["pages"].items():
                boxes = [f["box"] for f in p["fields"] if f["box"]]
                self.assertEqual(len(boxes), len(set(boxes)), f"{year} {page}")


class FieldTest(unittest.TestCase):
    num = {"len": 17, "type": "N", "const": None, "desc": "x"}

    def test_signed_amount_and_errors(self):
        self.assertEqual(sede.field(self.num, -11025), "N0000000000011025")
        self.assertEqual(sede.field(self.num, 945), "00000000000000945")
        with self.assertRaises(ValueError):
            sede.field(dict(self.num, type="Num"), -1)
        with self.assertRaises(ValueError):
            sede.field(dict(self.num, len=3), 12345)

    def test_latin(self):
        self.assertEqual(sede.latin("Núñez-García, José"), "NUÑEZ GARCIA JOSE")
        self.assertEqual(sede.latin("O’Brien (Pty) Ltd."), "O BRIEN PTY LTD")
        self.assertEqual(sede.latin("Иван"), "")


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.con, self.s = setup(name="Petrov, Ivan", iban="ES91 2100 0418 4502 0005 1332")
        us, de = client(self.con, "US"), client(self.con, "DE")
        for m in (2, 5, 8, 11):
            invoice(self.con, us, f"2026-{m:02d}-15", "6000", "extra_eu")
            invoice(self.con, de, f"2026-{m:02d}-16", "1000", "eu_b2b")
            expense(self.con, f"2026-{m:02d}-10", "1000", vat_kind="domestic", vat="210")

    def test_303_compensar(self):
        f = forms(self.con, self.s, "303")["3T"]
        t = sede.file_303(self.s, f).decode("iso-8859-1")
        self.assertEqual(len(t), 328 + 1581 + 1017 + 823 + 18)
        self.assertTrue(t.startswith("<T303020263T0000><AUX>") and t.endswith("</T303020263T0000>"))
        p1, p3 = t[328:328 + 1581], t[328 + 1581:328 + 1581 + 1017]
        self.assertEqual(at(p1, 13, 1), "C")                     # negative before 4T: a compensar
        self.assertEqual(at(p1, 730), "00000000000021000")       # [29] cuota deducible interior, 210.00 €
        self.assertEqual(at(p1, 1019), "N0000000000021000")      # [46]
        self.assertEqual(at(p3, 12), "00000000000100000")        # [59] servicios UE
        self.assertEqual(at(p3, 216, 5), "10000")                # [65] 100 %
        self.assertEqual(at(p3, 408), "N0000000000021000")       # [71]
        self.assertEqual((at(p1, 109, 9), at(p1, 127, 4)), ("223222  2", "2000"))  # flags outside 4T: no prorrata, 390, volumen
        self.assertEqual(at(p3, 425, 1), " ")                    # there is activity
        self.assertEqual(t[328 + 1581 + 1017 + 22:328 + 1581 + 1017 + 56].strip(), "")  # no IBAN unless refund

    def test_303_4t_refund_carries_iban(self):
        f = forms(self.con, self.s, "303")["4T"]
        t = sede.file_303(self.s, f).decode("iso-8859-1")
        did = t[328 + 1581 + 1017:328 + 1581 + 1017 + 823]
        self.assertEqual(at(t[328:], 13, 1), "D")
        self.assertEqual((at(t[328:], 115, 2), at(t[328:], 128, 1)), ("22", "2"))  # 4T: prorrata especial no, 390 not exonerated
        self.assertEqual(at(did, 23, 34).strip(), "ES9121000418450200051332")
        self.assertEqual(at(did, 194, 1), "1")
        lt = sede.file_303(dict(self.s, iban="LT12 1000 0111 0100 1000"), f).decode("iso-8859-1")
        self.assertEqual(lt[328 + 1581 + 1017 + 193], "2")       # SEPA outside Spain

    def test_130_casillas(self):
        f = forms(self.con, self.s, "130")["3T"]
        box = {b[0]: b[2] for b in f["boxes"]}
        t = sede.file_130(self.s, f).decode("iso-8859-1")
        self.assertEqual(len(t), 946)
        r = t[328:928]
        self.assertEqual(at(r, 13, 1), "I")
        self.assertEqual((at(r, 23, 60).strip(), at(r, 83, 20).strip()), ("PETROV", "IVAN"))
        self.assertEqual(int(at(r, 143)), box["03"])             # [03] rendimiento neto
        self.assertEqual(at(r, 381), at(r, 415))                 # [17] = [19] without a complementaria
        self.assertEqual(int(at(r, 415)), f["result"])           # [19]

    def test_349_records(self):
        self.con.execute("UPDATE clients SET tax_id = '123456789' WHERE country = 'DE'")  # number without prefix: country from client
        self.con.execute("""INSERT INTO expenses(date, supplier, supplier_tax_id, category, vat_kind, base_cents, vat_cents)
                            VALUES ('2026-08-03', 'Example Supplier Ltd', 'IE 1234567AB', 'software', 'reverse_eu', 1500, 315)""")
        f = forms(self.con, self.s, "349")["3T"]
        head, *ops = sede.file_349(self.s, f).decode("iso-8859-1").split("\r\n")
        self.assertEqual([len(r) for r in [head] + ops], [500, 500, 500])
        self.assertEqual((head[:17], head[17:57].strip(), head[135:137]), ("13492026X0000000T", "PETROV IVAN", "3T"))
        self.assertEqual((head[137:146], head[146:161]), ("000000002", "000000000101500"))  # 2 operators, 1015.00 €
        s_op = next(r for r in ops if r[132] == "S")
        i_op = next(r for r in ops if r[132] == "I")
        self.assertEqual((s_op[75:77], s_op[77:92].strip(), s_op[133:146]), ("DE", "123456789", "0000000100000"))
        self.assertEqual((i_op[75:77], i_op[77:92].strip(), i_op[92:132].strip()), ("IE", "1234567AB", "EXAMPLE SUPPLIER LTD"))

    def test_349_needs_eu_vat_id(self):
        self.con.execute("""INSERT INTO expenses(date, supplier, supplier_tax_id, category, vat_kind, base_cents, vat_cents)
                            VALUES ('2026-08-03', 'Somebody', '1234567', 'software', 'reverse_eu', 1500, 315)""")
        with self.assertRaises(ValueError):
            sede.file_349(self.s, forms(self.con, self.s, "349")["3T"])

    def test_151_beckham(self):
        s = dict(self.s, beckham_first_year="2026", residence=[{"from": "2025-01-01", "region": "valencia"}])
        f = next(f for _, fs in tax.forms(self.con, s, 2026) for f in fs if f["modelo"] == "151")
        t = sede.file_151(s, f).decode("iso-8859-1")
        self.assertEqual(len(t), 328 + 1150 + 800 + 800 + 1350 + 500 + 18)
        self.assertTrue(t.startswith("<T15102026" + "0A0000><AUX>"))
        p1, p5 = t[328:1478], t[1478:2278]
        p6, p10 = t[2278:3078], t[3078:4428]
        self.assertEqual((at(p1, 13, 1), at(p1, 983, 2), at(p5, 13, 2), at(p5, 117, 1)), ("I", "17", "12", "1"))
        self.assertEqual(int(at(p5, 15)), 28000_00)               # [02] ingresos: 4 × (6 000 + 1 000)
        self.assertEqual(int(at(p6, 648)), 28000_00)              # [08] total rendimientos netos
        self.assertEqual(int(at(p10, 825)), 6720_00)              # [19] 24 %
        self.assertEqual(int(at(p10, 876)) + int(at(p10, 893)), 6720_00)  # [22] + [23]
        self.assertEqual(int(at(p10, 1233)), f["result"])         # [43]

    def test_151_credits_voluntary_210(self):
        s = dict(self.s, beckham_first_year="2026", residence=[{"from": "2025-01-01", "region": "valencia"}],
                 irnr_paid={"2026-1T": 3000_00, "2026-2T": 4000_00})
        f = next(f for _, fs in tax.forms(self.con, s, 2026) for f in fs if f["modelo"] == "151")
        self.assertEqual(f["result"], 6720_00 - 7000_00)          # refund, not 6 720 € to pay
        p10 = sede.file_151(s, f).decode("iso-8859-1")[3078:4428]
        self.assertEqual((int(at(p10, 1080)), int(at(p10, 1131))), (7000_00, 7000_00))  # [34] and Epígrafe B [37]
        self.assertEqual(at(p10, 1233), "N0000000000028000")      # [43] −280,00 €


def quarters_303(year):
    """{case: the four 303 files of the year}: books with a refund in 4T, with IVA to pay, and empty."""
    refund, s = setup(name="Petrov, Ivan", iban="ES91 2100 0418 4502 0005 1332")
    pay, empty = setup()[0], setup()[0]
    us, de, es = client(refund, "US"), client(refund, "DE"), client(pay, "ES")
    for m in (2, 5, 8, 11):
        invoice(refund, us, f"{year}-{m:02d}-15", "6000", "extra_eu")
        invoice(refund, de, f"{year}-{m:02d}-16", "1000", "eu_b2b")
        expense(refund, f"{year}-{m:02d}-10", "1000", vat_kind="domestic", vat="210")
        invoice(pay, es, f"{year}-{m:02d}-15", "3000", "domestic", vat=21)
        expense(pay, f"{year}-{m:02d}-10", "100", vat_kind="reverse_eu", vat="21")
    return {case: [sede.file_303(s, f) for _, fs in tax.forms(con, s, year) for f in fs if f["modelo"] == "303"]
            for case, con in (("refund", refund), ("pay", pay), ("empty", empty))}


def fields_303(data: bytes, year: int) -> dict:
    """{(page, casilla or description): text} of a built file."""
    text, out = data.decode("iso-8859-1")[328:-18], {}
    for name in ("DP30301", "DP30303", "DP303DID"):
        page = sede.spec(f"303-{year}")["pages"][name]
        out |= {(name, f["box"] or f["desc"]): at(text, f["pos"], f["len"]) for f in page["fields"] if not f["desc"].startswith("Reservado")}
        text = text[page["length"]:]
    return out


# Position of every casilla the engine fills, copied from the workbook DR303e27.xlsx and not from gestor/dr.
POSITIONS_303_2027 = {
    "DP30301": {"01": 209, "03": 231, "04": 287, "06": 309, "07": 326, "09": 348, "10": 365, "11": 382, "12": 399, "13": 416,
                "14": 433, "15": 450, "27": 696, "28": 713, "29": 730, "30": 747, "31": 764, "36": 849, "37": 866, "38": 883,
                "39": 900, "45": 1002, "46": 1019},
    "DP30303": {"59": 12, "120": 46, "123": 80, "64": 199, "66": 221, "110": 255, "78": 272, "87": 289, "69": 340, "71": 425}}


class Files303ByYear(unittest.TestCase):
    def test_303_files_do_not_change(self):
        """Checksums of files compared with the workbook of their year. They also cover types, flags and reserved fields."""
        for year, expected in ((2026, {"refund": "441c4c51e74b150a", "pay": "60ec1e4ffb141b5f", "empty": "219dcbeda6913da5"}),
                               (2027, {"refund": "f5a4a886fb7702d2", "pay": "24e0893d4c713ed6", "empty": "ad991b51de6642f3"})):
            with self.subTest(year):
                self.assertEqual({case: hashlib.sha256(b"".join(files)).hexdigest()[:16] for case, files in quarters_303(year).items()}, expected)

    def test_303_2027_position_of_each_casilla(self):
        con, s = setup()
        f = next(f for _, fs in tax.forms(con, s, 2027) for f in fs if f["modelo"] == "303")
        self.assertEqual(f["c"].keys(), {box for page in POSITIONS_303_2027.values() for box in page})
        text = sede.file_303(s, dict(f, c={box: int(box) for box in f["c"]})).decode("iso-8859-1")
        for page, start in (("DP30301", 328), ("DP30303", 328 + 1581)):
            for box, pos in POSITIONS_303_2027[page].items():
                with self.subTest(page=page, casilla=box):
                    self.assertEqual(at(text[start:], pos), f"{int(box):017d}")

    def test_303_2027_positions(self):
        files = quarters_303(2027)
        t = files["refund"][2].decode("iso-8859-1")
        self.assertEqual(len(t), 328 + 1581 + 1017 + 823 + 18)
        self.assertTrue(t.startswith("<T303020273T0000><AUX>") and t.endswith("</T303020273T0000>"))
        p1, p3 = t[328:328 + 1581], t[328 + 1581:328 + 1581 + 1017]
        self.assertEqual((at(p1, 1036, 1), at(p1, 1037, 520)), ("0", " " * 520))  # reserved: Num takes zeros, An takes blanks
        self.assertEqual(at(p3, 357, 17 * 4), "0" * 17 * 4)      # reserved, [70], [109], [112]
        self.assertEqual(at(p3, 425), "N0000000000021000")       # [71]
        self.assertEqual(at(p3, 442, 1), " ")                    # there is activity
        self.assertEqual((at(p3, 443, 84), at(p3, 595, 17), at(p3, 612, 394)), ("0" * 84, "0" * 17, " " * 394))  # reserved
        self.assertEqual(at(files["pay"][0][328 + 1581:].decode("iso-8859-1"), 425), "00000000000063000")

    def test_303_2027_no_activity(self):
        for data in quarters_303(2027)["empty"]:
            t = data.decode("iso-8859-1")
            p3 = t[328 + 1581:328 + 1581 + 1017]
            self.assertEqual((at(t[328:], 13, 1), at(p3, 425), at(p3, 442, 1)), ("N", "0" * 17, "X"))

    def test_303_2027_same_values_as_2026(self):
        old, new = quarters_303(2026), quarters_303(2027)
        for case in old:
            for q in range(4):
                a, b = fields_303(old[case][q], 2026), fields_303(new[case][q], 2027)
                for key in a.keys() | b.keys():
                    with self.subTest(case=case, quarter=q + 1, field=key):
                        if key == ("DP30301", "Devengo (2) - Ejercicio"):
                            self.assertEqual((a[key], b[key]), ("2026", "2027"))
                        elif key in a and key in b:
                            self.assertEqual(a[key], b[key])
                        else:  # only one layout has it: gestor must not fill it
                            self.assertEqual(a.get(key, b.get(key)).strip(" 0"), "")

    def test_303_only_for_years_with_a_layout(self):
        self.addCleanup(i18n.current.reset, i18n.current.set("ru"))  # calling the MCP method directly leaves the profile's language set
        con, s = setup()
        for year in (2025, 2028):
            f = next(f for _, fs in tax.forms(con, s, year) for f in fs if f["modelo"] == "303")
            self.assertFalse(sede.available(f))
            with self.assertRaisesRegex(ValueError, f"2026, 2027.*{year}"):
                sede.file_303(s, f)
        with tempfile.TemporaryDirectory() as tmp:
            profile = db.connect(Path(tmp) / "t.db")
            db.save_settings(profile, s)
            profile.close()
            app, mcp = make_app(Path(tmp)), Gestor(Path(tmp), "t")
            for year, offered in ((2025, False), (2026, True), (2027, True), (2028, False)):
                with self.subTest(year=year):
                    f = next(f for _, fs in tax.forms(con, s, year) for f in fs if f["modelo"] == "303")
                    link = f"/sede/{year}/1T/303"
                    self.assertEqual(link in next_step(f, None, f["deadline"]), offered)
                    self.assertEqual(get(app, link, "t")[0][:3], "200" if offered else "404")
                    self.assertEqual("sede_file" in mcp.declaration("303", year, "1T"), offered)


if __name__ == "__main__":
    unittest.main()
