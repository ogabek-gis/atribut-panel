# -*- coding: utf-8 -*-
"""Qiymatlarni o'girish, lug'atlar va sozlamalar fayli."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

from qgis.core import NULL, QgsFeature, QgsField, QgsVectorLayer  # noqa: E402
from qgis.PyQt.QtCore import QDate, QTime, QVariant  # noqa: E402

from atribut_panel import config as cfg  # noqa: E402
from atribut_panel.editors import text_to_value, value_to_text  # noqa: E402
from atribut_panel.lookups import Lookup, natural_key, norm_code  # noqa: E402


class Conversions(unittest.TestCase):
    def test_int64_keeps_precision(self):
        self.assertEqual(text_to_value(QgsField("a", QVariant.LongLong), "9007199254740993"), 9007199254740993)

    def test_int_accepts_whole_numbers_only(self):
        f = QgsField("a", QVariant.Int)
        self.assertEqual(text_to_value(f, "1 234"), 1234)
        self.assertEqual(text_to_value(f, "4.0"), 4)
        for bad in ("1.7", "abc", "-", "2147483648", "nan", "inf"):
            with self.assertRaises((ValueError, OverflowError), msg=bad):
                text_to_value(f, bad)

    def test_double(self):
        f = QgsField("a", QVariant.Double)
        self.assertEqual(text_to_value(f, "1,5"), 1.5)
        with self.assertRaises(ValueError):
            text_to_value(f, "nan")

    def test_empty_is_null(self):
        self.assertEqual(text_to_value(QgsField("a", QVariant.Int), "  "), NULL)

    def test_date_and_time(self):
        self.assertEqual(text_to_value(QgsField("a", QVariant.Date), "2026-12-08"), QDate(2026, 12, 8))
        t = text_to_value(QgsField("a", QVariant.Time), "10:20:30")
        self.assertEqual(t, QTime(10, 20, 30))
        self.assertEqual(value_to_text(t), "10:20:30")


class Codes(unittest.TestCase):
    def test_norm_code(self):
        for raw, want in ((4, "4"), (4.0, "4"), (" 4 ", "4"), ("4.0", "4"), ("01", "01"), ("A1", "A1"), (NULL, "")):
            self.assertEqual(norm_code(raw), want, raw)

    def test_natural_key_never_fails(self):
        self.assertEqual(sorted(["b", "10", "--5", "9", "²"], key=natural_key)[:2], ["9", "10"])

    def _lookup(self, field_type, value, spec_code):
        layer = QgsVectorLayer(f"Point?field=kod:{field_type}&field=nom:string", "t", "memory")
        f = QgsFeature(layer.fields())
        f["kod"], f["nom"] = value, "Data"
        layer.dataProvider().addFeatures([f])
        lk = Lookup({"id": "x", "code_field": "kod", "name_field": "nom", "values": {spec_code: "Spec"}})
        lk.build(layer)
        return lk.sorted_codes()

    def test_leading_zero_codes(self):
        self.assertEqual(self._lookup("string", "01", "1"), ["01", "1"])  # matnda boshqa-boshqa kodlar
        self.assertEqual(self._lookup("integer", 4, "04"), ["4"])         # son maydonida bitta kod


class Config(unittest.TestCase):
    def _load(self, text):
        path = cfg.ensure_user_config()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        return cfg.load_config()

    def test_default_is_valid(self):
        conf, error = cfg.load_config()
        self.assertIsNone(error)
        self.assertIs(cfg.validate(conf), conf)

    def test_errors_fall_back_to_default(self):
        for bad in ("{bad", "[]", "{}", json.dumps({"profiles": [{"lookups": [{"id": "a"}]}]}),
                    json.dumps({"profiles": [{"readonly": "fid"}]})):
            conf, error = self._load(bad)
            self.assertTrue(error, bad)
            self.assertEqual(conf["profiles"][0]["name"], "land_use")


if __name__ == "__main__":
    harness.main()
