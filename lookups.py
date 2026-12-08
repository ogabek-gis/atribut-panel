# -*- coding: utf-8 -*-
"""Kod ↔ nom juftliklari (sinf1_kod/sinf1 va h.k.) uchun lug'atlar.

Lug'at ikki manbadan yig'iladi:
  1) sozlamadagi "values" (rasmiy klassifikator);
  2) qatlamdagi mavjud ma'lumotlar (kod+nom juftliklari, ota-kod bilan birga).
Ma'lumotdagi yozilish (masalan, apostrof turi) ustun turadi — shunda tahrir
mavjud qiymatlarni "buzmaydi".
"""
from qgis.core import QgsFeatureRequest, NULL


def is_null(v):
    return v is None or v == NULL or (hasattr(v, "isNull") and not isinstance(v, str) and v.isNull())


def norm_code(v):
    """4, 4.0, '4', ' 4 ' → '4'. NULL → ''."""
    if is_null(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    try:
        return str(int(s))
    except ValueError:
        pass
    try:
        f = float(s)
        if f.is_integer():
            return str(int(f))
    except ValueError:
        pass
    return s


class Lookup:
    def __init__(self, spec):
        self.id = spec["id"]
        self.code_field = spec["code_field"]
        self.name_field = spec.get("name_field")
        self.parent_id = spec.get("parent")
        self.parent_from_prefix = bool(spec.get("parent_from_prefix"))
        self._spec_values = spec.get("values") or {}
        self.entries = {}  # code -> {"name": str, "parent": str}
        self.parent_code_field = None  # dock tomonidan o'rnatiladi

    # ------------------------------------------------------------------ build
    def build(self, layer):
        self.entries = {}
        for code, val in self._spec_values.items():
            if isinstance(val, dict):
                self.entries[norm_code(code)] = {"name": val.get("name", ""),
                                                 "parent": norm_code(val.get("parent"))}
            else:
                self.entries[norm_code(code)] = {"name": str(val), "parent": ""}

        fields = layer.fields()
        attrs = [self.code_field]
        if self.name_field and fields.indexOf(self.name_field) >= 0:
            attrs.append(self.name_field)
        if self.parent_code_field and fields.indexOf(self.parent_code_field) >= 0:
            attrs.append(self.parent_code_field)

        req = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
        req.setSubsetOfAttributes(attrs, fields)
        seen = set()
        for f in layer.getFeatures(req):
            code = norm_code(f[self.code_field])
            if not code:
                continue
            name = f[self.name_field] if len(attrs) > 1 and self.name_field in attrs else None
            parent = norm_code(f[self.parent_code_field]) if self.parent_code_field in attrs else ""
            key = (code, "" if is_null(name) else str(name), parent)
            if key in seen:
                continue
            seen.add(key)
            ent = self.entries.setdefault(code, {"name": "", "parent": ""})
            if not is_null(name) and str(name).strip():
                ent["name"] = str(name)
            if parent and not ent["parent"]:
                ent["parent"] = parent

        if self.parent_from_prefix:
            for code, ent in self.entries.items():
                if not ent["parent"] and len(code) > 1 and code.isdigit():
                    ent["parent"] = code[:-1]

    # ---------------------------------------------------------------- queries
    def sorted_codes(self):
        def key(c):
            return (0, int(c), "") if c.lstrip("-").isdigit() else (1, 0, c)
        return sorted(self.entries, key=key)

    def name(self, code):
        ent = self.entries.get(norm_code(code))
        return ent["name"] if ent else ""

    def parent_of(self, code):
        ent = self.entries.get(norm_code(code))
        return ent["parent"] if ent else ""

    def label(self, code):
        n = self.name(code)
        return f"{code} - {n}" if n else str(code)
