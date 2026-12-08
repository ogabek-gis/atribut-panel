# -*- coding: utf-8 -*-
"""Sozlamalar: standart JSON + foydalanuvchi profilidagi nusxa."""
import json
import os
import shutil

from qgis.core import QgsApplication, QgsMessageLog, Qgis

PLUGIN_DIR = os.path.dirname(__file__)
DEFAULT_PATH = os.path.join(PLUGIN_DIR, "config", "default.json")
LOG_TAG = "Atribut Paneli"


def user_config_path():
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "atribut_panel", "config.json")


def ensure_user_config():
    """Foydalanuvchi nusxasini yaratadi (agar yo'q bo'lsa) va yo'lini qaytaradi."""
    path = user_config_path()
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copyfile(DEFAULT_PATH, path)
    return path


def _read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_config():
    """Foydalanuvchi sozlamasi bo'lsa — o'sha, aks holda standart."""
    path = user_config_path()
    if os.path.exists(path):
        try:
            return _read(path)
        except Exception as exc:  # noqa: BLE001
            QgsMessageLog.logMessage(
                f"config.json o'qilmadi ({exc}); standart sozlama ishlatiladi.", LOG_TAG, Qgis.Warning)
    return _read(DEFAULT_PATH)


EMPTY_PROFILE = {
    "name": "",
    "groups": [],
    "labels": {},
    "readonly": [],
    "multiline": [],
    "checkbox": [],
    "no_suggest": [],
    "no_copy": [],
    "auto_now": [],
    "decimals": {},
    "lookups": [],
    "geometry": {},
    "id_generator": {},
    "unique": [],
    "title_expression": "",
}


def profile_for_layer(config, layer):
    """Qatlam maydonlariga mos keladigan birinchi profil (yoki umumiy profil)."""
    names = set(layer.fields().names())
    for prof in config.get("profiles", []):
        need = prof.get("match_fields") or []
        if need and set(need).issubset(names):
            merged = dict(EMPTY_PROFILE)
            merged.update(prof)
            return merged
    return dict(EMPTY_PROFILE)
