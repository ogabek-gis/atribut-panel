# -*- coding: utf-8 -*-
"""Asboblar: shablon, nusxalash, geometriya, identifikator, yorliqlar, sozlama."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

from qgis.core import NULL  # noqa: E402
from qgis.PyQt.QtCore import Qt  # noqa: E402
from qgis.PyQt.QtTest import QTest  # noqa: E402
from qgis.PyQt.QtWidgets import QAction, QApplication  # noqa: E402

from atribut_panel import config as cfg  # noqa: E402


class Tools(harness.PanelCase):
    def setUp(self):
        super().setUp()
        self.dock._store_presets({})

    def test_copy_paste_skips_identifiers(self):
        self.select(0)
        self.dock._copy()
        self.select(2)
        self.dock._paste()
        self.dock.apply()
        self.assertEqual(self.values(2, "lu_id", "sinf1_kod", "sinf2_kod", "sinf2"),
                         ("S_11_00001", 4, 42, "Kanallar"))

    def test_paste_ignores_foreign_clipboard(self):
        self.select(0)
        QApplication.clipboard().setText('{"_atribut_panel": 1, "values": [1]}')
        self.dock._paste()
        self.assertFalse(self.dock._has_changes())

    def test_preset_with_child_code_sets_parent(self):
        self.dock._store_presets({"Kanal": {"sinf2_kod": "42"}})
        self.select(2)
        self.dock._apply_preset("Kanal")
        self.dock.apply()
        self.assertEqual(self.values(2, "sinf1_kod", "sinf2_kod"), (4, 42))

    def test_preset_with_parent_code_clears_stale_child(self):
        self.select(2)
        self.dock._set_texts({"sinf1_kod": "4"})
        self.dock.apply()
        self.assertEqual(self.values(2, "sinf1_kod", "sinf2_kod"), (4, NULL))

    def test_delete_preset_from_menu(self):
        self.dock._store_presets({"A": {"nomi": "x"}, "B": {"nomi": "y"}})
        self.dock._fill_presets_menu()
        sub = [a.menu() for a in self.dock.presets_menu.actions() if a.menu()][0]
        sub.actions()[0].trigger()
        self.assertEqual(list(self.dock._load_presets()), ["B"])

    def test_shortcuts_win_over_main_window(self):
        hits = []
        for key in ("Ctrl+Shift+V", "Ctrl+1", "Ctrl+F"):
            action = QAction(key, self.iface.window)
            action.setShortcut(key)
            action.triggered.connect(lambda _c=False, k=key: hits.append(k))
            self.iface.window.addAction(action)
        self.dock._store_presets({"P": {"nomi": "shablon"}})
        self.dock._fill_presets_menu()  # menyu ochilgandan keyin ham ishlashi kerak
        self.select(0)
        self.dock._copy()
        self.iface.window.show()
        self.iface.window.activateWindow()
        line = self.dock.editors["lu_id"]._line
        line.setFocus()
        QTest.qWait(50)
        QTest.keyClick(line, Qt.Key_V, Qt.ControlModifier | Qt.ShiftModifier)
        self.assertIn("qo'yildi", self.message())
        QTest.keyClick(line, Qt.Key_1, Qt.ControlModifier)
        self.assertEqual(self.dock.editors["nomi"]._text(), "shablon")
        QTest.keyClick(line, Qt.Key_F, Qt.ControlModifier)
        self.assertTrue(self.dock.search.hasFocus())
        self.assertEqual(hits, [])

    def test_geometry_per_feature(self):
        self.select(0, 1)
        self.dock._compute_geometry()
        self.dock.apply()
        for row in (0, 1):
            self.assertAlmostEqual(self.values(row, "maydon_ga")[0], 1.0, delta=0.01)
        self.assertEqual(self.values(2, "maydon_ga"), (NULL,))

    def _generate(self, pattern, row=0):
        self.dock.profile["id_generator"] = {"field": "lu_id", "pattern": pattern}
        self.select(row)
        self.dock._generate_id()
        self.dock.apply()
        return self.values(row, "lu_id")[0]

    def test_generate_id(self):
        self.assertEqual(self._generate("S_{sinf2_kod}_{seq:05d}"), "S_42_00002")

    def test_generate_id_with_suffix(self):
        self.assertEqual(self._generate("S_{seq:03d}_{zona_kod}"), "S_001_3")
        self.assertEqual(self._generate("S_{seq:03d}_{zona_kod}", row=1), "S_002_3")

    def test_generate_id_bad_pattern(self):
        self.assertEqual(self._generate("S_{seq:zz}"), "S_42_00001")
        self.assertIn("shabloni", self.message())

    def test_generate_id_only_fills_empty_in_multi(self):
        self.layer.startEditing()
        idx = self.layer.fields().indexOf("lu_id")
        self.layer.changeAttributeValue(self.ids[1], idx, NULL)
        self.select(0, 1)
        self.dock._generate_id()
        self.dock.apply()
        self.assertEqual(self.values(0, "lu_id"), ("S_42_00001",))
        # bazada hali turgan S_41_00001 qayta berilmaydi
        self.assertEqual(self.values(1, "lu_id"), ("S_41_00002",))

    def test_duplicate_warning(self):
        self.select(1)
        self.dock.editors["lu_id"].set_value("S_42_00001")
        self.dock.apply(silent=True)
        self.assertIn("takrorlanmoqda", self.message())

    def test_broken_config_is_reported(self):
        path = cfg.ensure_user_config()
        self.addCleanup(os.remove, path)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{bad")
        self.dock.reload_config()
        self.assertIn("xato", self.message())


if __name__ == "__main__":
    harness.main()
