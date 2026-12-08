# -*- coding: utf-8 -*-
import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction
from qgis.core import QgsSettings

from .dock import AtributDock

MENU = "&Atribut Paneli"


class AtributPanelPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.dock = None
        self.action = None

    def initGui(self):  # noqa: N802
        icon = QIcon(os.path.join(os.path.dirname(__file__), "icon.svg"))
        self.action = QAction(icon, "Atributlar paneli", self.iface.mainWindow())
        self.action.setObjectName("AtributPaneliToggle")
        self.action.setCheckable(True)
        self.action.setToolTip("Tanlangan obyekt atributlarini o'ng panelda tahrirlash")
        self.action.toggled.connect(self._toggle)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu(MENU, self.action)
        # Settings → Keyboard Shortcuts orqali tugma biriktirish mumkin
        self.iface.registerMainWindowAction(self.action, "")

        self.dock = AtributDock(self.iface, self.iface.mainWindow())
        self.iface.addDockWidget(Qt.RightDockWidgetArea, self.dock)
        self.dock.visibilityChanged.connect(self._on_visibility)
        visible = QgsSettings().value("atribut_panel/visible", True, type=bool)
        self.dock.setVisible(visible)
        self.action.setChecked(visible)

    def _toggle(self, on):
        if self.dock is not None:
            self.dock.setVisible(on)
            if on:
                self.dock.raise_()

    def _on_visibility(self, visible):
        if self.action is not None:
            self.action.blockSignals(True)
            self.action.setChecked(not self.dock.isHidden())
            self.action.blockSignals(False)
        QgsSettings().setValue("atribut_panel/visible", not self.dock.isHidden())

    def unload(self):
        if self.dock is not None:
            self.dock.cleanup()
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        if self.action is not None:
            self.iface.unregisterMainWindowAction(self.action)
            self.iface.removePluginVectorMenu(MENU, self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None
