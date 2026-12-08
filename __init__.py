# -*- coding: utf-8 -*-
"""Atribut Paneli — ArcGIS Pro uslubidagi atribut tahrirlash paneli."""


def classFactory(iface):  # noqa: N802 (QGIS talabi)
    from .plugin import AtributPanelPlugin
    return AtributPanelPlugin(iface)
