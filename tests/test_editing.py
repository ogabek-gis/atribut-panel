# -*- coding: utf-8 -*-
"""Panel orqali tahrirlash: yozish, kaskad, undo, saqlash."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

from qgis.core import NULL, QgsFeature, QgsGeometry, QgsProject, QgsRectangle, QgsVectorLayer  # noqa: E402
from qgis.PyQt.QtCore import QByteArray, QVariant  # noqa: E402
from qgis.PyQt.QtTest import QTest  # noqa: E402

from atribut_panel.editors import MIXED  # noqa: E402


class Editing(harness.PanelCase):
    def type(self, name, text):
        QTest.keyClicks(self.dock.editors[name]._line, text)

    def test_single_feature_is_one_undo_step(self):
        self.select(0)
        self.type("nomi", "Anhor")
        self.assertTrue(self.dock.apply())
        self.assertEqual(self.values(0, "nomi"), ("Anhor",))
        self.assertNotEqual(self.values(0, "updated_at"), (NULL,))
        self.assertEqual(self.layer.undoStack().count(), 1)
        self.layer.undoStack().undo()
        self.assertEqual(self.values(0, "nomi", "updated_at"), (NULL, NULL))

    def test_multi_writes_only_changed_fields(self):
        self.select(0, 2)
        self.assertIs(self.dock.editors["lu_id"].current(), MIXED)
        self.type("nomi", "X")
        self.dock.apply()
        self.assertEqual(self.values(0, "lu_id", "nomi"), ("S_42_00001", "X"))
        self.assertEqual(self.values(2, "lu_id", "nomi"), ("S_11_00001", "X"))
        self.assertEqual(self.values(1, "nomi"), (NULL,))

    def test_auto_apply(self):
        self.select(0)
        self.type("nomi", "Avto")
        QTest.qWait(900)
        self.assertEqual(self.values(0, "nomi"), ("Avto",))

    def test_pending_value_goes_to_old_feature_on_selection_change(self):
        self.select(0)
        self.type("nomi", "Birinchi")
        self.select(1)
        self.assertEqual(self.values(0, "nomi") + self.values(1, "nomi"), ("Birinchi", NULL))

    def test_osm_id_larger_than_32_bits(self):
        self.select(0)
        self.type("osm_id", "12345678901")
        self.dock.apply()
        self.assertEqual(self.values(0, "osm_id"), (12345678901,))

    def test_invalid_number_is_not_written(self):
        self.select(0)
        self.type("osm_id", "99999999999999999999")
        self.assertFalse(self.dock.apply(silent=True))
        self.assertEqual(self.values(0, "osm_id"), (NULL,))
        self.dock.revert()

    def test_cascade_child_sets_parent_and_parent_clears_child(self):
        self.select(2)
        ed = self.dock.editors["sinf2_kod"]
        ed.set_filter(None)
        ed._select_index(ed.widget.findData("42"))
        self.dock.apply()
        self.assertEqual(self.values(2, "sinf1_kod", "sinf1", "sinf2_kod", "sinf2"),
                         (4, "Suv", 42, "Kanallar"))
        parent = self.dock.editors["sinf1_kod"]
        parent._select_index(parent.widget.findData("1"))
        self.dock.apply()
        self.assertEqual(self.values(2, "sinf1_kod", "sinf2_kod", "sinf2"), (1, NULL, NULL))

    def test_toggle_editing_off_stays_off(self):
        self.layer.startEditing()
        self.select(0)
        self.type("nomi", "abc")
        self.dock._toggle_editing()
        QTest.qWait(900)
        self.assertFalse(self.layer.isEditable())
        self.assertEqual(self.values(0, "nomi"), ("abc",))

    def test_commit_flushes_pending_value(self):
        self.layer.startEditing()
        self.select(0)
        self.type("nomi", "saqla")
        self.assertTrue(self.layer.commitChanges())
        self.assertEqual(self.values(0, "nomi"), ("saqla",))

    def test_unload_flushes_pending_value(self):
        self.select(0)
        self.type("nomi", "oxirgi")
        self.dock.cleanup()
        self.assertEqual(self.values(0, "nomi"), ("oxirgi",))

    def test_new_feature_keeps_working_after_save(self):
        self.layer.startEditing()
        f = QgsFeature(self.layer.fields())
        f.setGeometry(QgsGeometry.fromRect(QgsRectangle(0, 0, 1, 1)))
        self.layer.addFeature(f)
        self.layer.selectByIds([f.id()])
        self.layer.commitChanges(False)
        self.type("nomi", "yangi")
        self.assertTrue(self.dock.apply())
        fid = self.layer.selectedFeatureIds()[0]
        self.assertGreater(fid, 0)
        self.assertEqual(self.layer.getFeature(fid)["nomi"], "yangi")

    def test_save_button_follows_layer_state(self):
        self.layer.startEditing()
        self.assertFalse(self.dock.act_save_layer.isEnabled())
        self.layer.changeGeometry(self.ids[0], QgsGeometry.fromRect(QgsRectangle(0, 0, 1, 1)))
        self.assertTrue(self.dock.act_save_layer.isEnabled())
        self.layer.commitChanges(False)
        self.assertFalse(self.dock.act_save_layer.isEnabled())

    def test_tree_titles_follow_edits(self):
        self.select(0)
        self.dock.editors["lu_id"]._line.clear()
        self.type("lu_id", "YANGI")
        self.dock.apply()
        self.assertIn("YANGI", self.dock.tree.topLevelItem(0).child(0).text(0))

    def test_collapsed_group_hides_its_fields(self):
        self.iface.window.show()
        self.select(0)
        QTest.qWait(50)
        ed = self.dock.editors["updated_at"]
        box = [b for b, rows in self.dock.groups if ed in rows][0]
        box.setCollapsed(True)
        self.select(1)
        self.assertFalse(ed.widget.isVisible())
        box.setCollapsed(False)
        self.assertTrue(ed.widget.isVisible())
        box.setCollapsed(True)
        self.dock.search.setText("updated")  # qidiruv yopiq guruhni ochadi
        self.assertTrue(ed.widget.isVisible())
        self.assertFalse(self.dock.editors["nomi"].widget.isVisible())

    def test_odd_layer_without_profile(self):
        layer = QgsVectorLayer("Point?field=a:string&field=blob:binary&field=d:double", "x", "memory")
        f = QgsFeature(layer.fields())
        self.assertEqual(layer.fields().field("blob").type(), QVariant.ByteArray)
        f["a"], f["blob"], f["d"] = "--5", QByteArray(b"abc"), 1.5
        layer.dataProvider().addFeatures([f])
        QgsProject.instance().addMapLayer(layer)
        self.iface.setActiveLayer(layer)
        layer.selectAll()
        self.assertEqual(list(self.dock.editors), ["a", "blob", "d"])
        self.assertTrue(self.dock.editors["blob"].readonly)
        self.assertIn("3 bayt", self.dock.editors["blob"]._text())
        self.assertFalse(self.dock.editors["d"].readonly)


if __name__ == "__main__":
    harness.main()
