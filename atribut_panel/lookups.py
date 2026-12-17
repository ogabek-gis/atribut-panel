# -*- coding: utf-8 -*-
"""Kod ↔ nom juftliklari (sinf1_kod/sinf1 va h.k.) uchun lug'atlar.

Lug'at ikki manbadan yig'iladi:
  1) sozlamadagi "values" (rasmiy klassifikator);
  2) qatlamdagi mavjud ma'lumotlar (kod+nom juftliklari, ota-kod bilan birga).
Ma'lumotdagi yozilish (masalan, apostrof turi) ustun turadi — shunda tahrir
mavjud qiymatlarni "buzmaydi".
"""
import re

from qgis.core import QgsFeatureRequest, NULL


def is_null(v):
    return v is None or v == NULL or (hasattr(v, "isNull") and not isinstance(v, str) and v.isNull())


def norm_code(v):
    """4, 4.0, '4', ' 4 ', '4.0' → '4'. NULL → ''. Boshidagi nollar saqlanadi: '01' → '01'."""
    if is_null(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    m = re.fullmatch(r"(-?[0-9]+)(?:\.0*)?", s)
    return m.group(1) if m else s


def natural_key(text):
    """Tartiblash kaliti: avval butun sonlar (qiymati bo'yicha), keyin matnlar."""
    if re.fullmatch(r"-?[0-9]+", text):
        return (0, int(text), text)
    return (1, 0, text.lower())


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
        fields = layer.fields()
        numeric = fields.field(self.code_field).isNumeric()

        def spec_code(code):
            code = norm_code(code)
            # son maydonida 4 turadi, sozlamada esa "04" yozilgan bo'lishi mumkin
            return str(int(code)) if numeric and re.fullmatch(r"-?[0-9]+", code) else code

        for code, val in self._spec_values.items():
            if isinstance(val, dict):
                self.entries[spec_code(code)] = {"name": val.get("name", ""),
                                                 "parent": spec_code(val.get("parent"))}
            else:
                self.entries[spec_code(code)] = {"name": str(val), "parent": ""}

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
        return sorted(self.entries, key=natural_key)

    def name(self, code):
        ent = self.entries.get(norm_code(code))
        return ent["name"] if ent else ""

    def parent_of(self, code):
        ent = self.entries.get(norm_code(code))
        return ent["parent"] if ent else ""

    def label(self, code):
        n = self.name(code)
        return f"{code} - {n}" if n else str(code)
