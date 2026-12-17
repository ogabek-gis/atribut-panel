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


def validate(config):
    """Tuzilishni tekshiradi; xato bo'lsa tushunarli matnli ValueError ko'taradi."""
    profiles = config.get("profiles") if isinstance(config, dict) else None
    if not isinstance(profiles, list):
        raise ValueError("“profiles” ro'yxati yo'q")
    for n, prof in enumerate(profiles, 1):
        if not isinstance(prof, dict):
            raise ValueError(f"{n}-profil obyekt emas")
        where = f"“{prof.get('name') or n}” profili"
        for key, empty in EMPTY_PROFILE.items():
            if key in prof and not isinstance(prof[key], type(empty)):
                raise ValueError(f"{where}: “{key}” noto'g'ri turda")
        for spec in prof.get("lookups", []):
            if not isinstance(spec, dict) or not spec.get("id") or not spec.get("code_field"):
                raise ValueError(f"{where}: “lookups” ichida “id” va “code_field” bo'lishi shart")
        for group in prof.get("groups", []):
            if not isinstance(group, dict):
                raise ValueError(f"{where}: “groups” ichida obyekt bo'lishi kerak")
    return config


def load_config():
    """(sozlama, xato) qaytaradi. Foydalanuvchi fayli buzuq bo'lsa, standart sozlama va xato matni."""
    path = user_config_path()
    if os.path.exists(path):
        try:
            return validate(_read(path)), None
        except (OSError, ValueError) as exc:  # JSONDecodeError ham ValueError
            QgsMessageLog.logMessage(
                f"config.json o'qilmadi ({exc}); standart sozlama ishlatiladi.", LOG_TAG, Qgis.Warning)
            return _read(DEFAULT_PATH), str(exc)
    return _read(DEFAULT_PATH), None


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
