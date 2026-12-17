# -*- coding: utf-8 -*-
"""Testlar uchun umumiy muhit: oynasiz QGIS, soxta iface va namuna qatlam."""
import faulthandler
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
faulthandler.enable()
faulthandler.dump_traceback_later(50, exit=True)  # modal oyna ochilib qolsa, test osilib qolmasin
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from qgis.core import (QgsApplication, QgsFeature, QgsGeometry, QgsProject,  # noqa: E402
                       QgsRectangle, QgsVectorLayer)
from qgis.gui import QgsMapCanvas  # noqa: E402
from qgis.PyQt.QtCore import QObject, QSize, pyqtSignal  # noqa: E402
from qgis.PyQt.QtWidgets import QAction, QMainWindow  # noqa: E402

PROFILE_DIR = tempfile.mkdtemp(prefix="atribut_panel_test_")
APP = QgsApplication([], True, PROFILE_DIR)
APP.initQgis()

# PyQt signal ichidagi xatoda jarayonni yiqitadi; testlar uni oddiy xato sifatida ko'rsin
SLOT_ERRORS = []
sys.excepthook = lambda tp, val, tb: SLOT_ERRORS.append(val)

FIELDS = ("lu_id:string", "sinf1_kod:integer", "sinf1:string", "sinf2_kod:integer", "sinf2:string",
          "zona_kod:integer", "zona:string", "osm_id:int8", "nomi:string", "maydon_ga:double",
          "updated_at:string")
ROWS = ((4, "Suv", 42, "Kanallar"), (4, "Suv", 41, "Daryolar"), (1, "Qishloq", 11, "Ekin"))


class FakeIface(QObject):
    currentLayerChanged = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.window = QMainWindow()
        self.canvas = QgsMapCanvas()
        self.layer = None
        self.toggle = QAction("toggle")
        self.save = QAction("save")
        self.toggle.triggered.connect(self._toggle)
        self.save.triggered.connect(lambda: self.layer.commitChanges(False))

    def _toggle(self):
        """QGIS kabi: o'zgarish bo'lsa saqlaydi, bo'lmasa shunchaki rollBack qiladi."""
        if not self.layer.isEditable():
            self.layer.startEditing()
        elif self.layer.isModified():
            self.layer.commitChanges()
        else:
            self.layer.rollBack()

    def mainWindow(self):
        return self.window

    def mapCanvas(self):
        return self.canvas

    def activeLayer(self):
        return self.layer

    def setActiveLayer(self, layer):
        self.layer = layer
        self.currentLayerChanged.emit(layer)

    def actionToggleEditing(self):
        return self.toggle

    def actionSaveActiveLayerEdits(self):
        return self.save

    def iconSize(self, _dock=False):
        return QSize(16, 16)


def make_layer():
    layer = QgsVectorLayer("Polygon?crs=EPSG:32641&field=" + "&field=".join(FIELDS), "land_use", "memory")
    feats = []
    for i, (c1, n1, c2, n2) in enumerate(ROWS):
        f = QgsFeature(layer.fields())
        x = 500000 + i * 200
        f.setGeometry(QgsGeometry.fromRect(QgsRectangle(x, 4500000, x + 100, 4500100)))
        for k, v in (("lu_id", f"S_{c2}_00001"), ("sinf1_kod", c1), ("sinf1", n1),
                     ("sinf2_kod", c2), ("sinf2", n2), ("zona_kod", 3)):
            f[k] = v
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    return layer


class PanelCase(unittest.TestCase):
    """Har bir test yangi qatlam va yangi panel bilan ishlaydi."""

    def setUp(self):
        from atribut_panel.dock import AtributDock
        SLOT_ERRORS.clear()
        # kutilmagan savol oynasi testni osiltirmasin
        for name in ("question", "warning", "information"):
            p = mock.patch(f"atribut_panel.dock.QMessageBox.{name}", side_effect=AssertionError("modal oyna"))
            p.start()
            self.addCleanup(p.stop)
        self.iface = FakeIface()
        self.layer = make_layer()
        QgsProject.instance().addMapLayer(self.layer)
        self.iface.layer = self.layer
        self.ids = sorted(self.layer.allFeatureIds())
        self.dock = AtributDock(self.iface, self.iface.window)
        self.iface.window.addDockWidget(2, self.dock)

    def tearDown(self):
        self.dock.cleanup()
        self.iface.window.close()
        QgsProject.instance().removeAllMapLayers()
        self.assertEqual(SLOT_ERRORS, [])

    def select(self, *rows):
        self.layer.selectByIds([self.ids[r] for r in rows])

    def values(self, row, *names):
        f = self.layer.getFeature(self.ids[row])
        return tuple(f[n] for n in names)

    def message(self):
        item = self.dock.bar.currentItem()
        return item.title() + " " + item.text() if item else ""


def main():
    """unittest.main(), lekin QGIS obyektlarini yo'q qilishdagi qulashlarsiz chiqadi."""
    result = unittest.main(module="__main__", exit=False, verbosity=2).result
    if os.environ.get("GITHUB_ACTIONS"):  # xatolar Actions sahifasida logsiz ham ko'rinsin
        for test, trace in result.failures + result.errors:
            text = trace[-1500:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
            print(f"::error title={test.id()}::{text}")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0 if result.wasSuccessful() and result.testsRun else 1)
