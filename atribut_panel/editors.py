# -*- coding: utf-8 -*-
"""Panel ichidagi maydon muharrirlari.

Har bir muharrir quyidagi holatlarni biladi:
  * bitta qiymat / NULL / «turli qiymatlar» (bir nechta obyekt tanlanganda);
  * o'zgartirilgan (dirty) — faqat shu maydonlar saqlanadi;
  * hisoblangan (har bir obyekt uchun alohida qiymat, masalan maydon yuzasi).
"""
import math

from qgis.PyQt.QtCore import (QByteArray, QDate, QDateTime, QObject, QRegularExpression, Qt, QTime,
                              QVariant, pyqtSignal)
from qgis.PyQt.QtGui import QFontMetrics, QRegularExpressionValidator
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QCompleter, QLabel, QLineEdit,
                                 QPlainTextEdit, QSizePolicy)
from qgis.core import NULL
from qgis.gui import QgsMultiEditToolButton

from .lookups import is_null, norm_code


class _Mixed:
    def __repr__(self):
        return "<MIXED>"


MIXED = _Mixed()
MIXED_TEXT = "Turli qiymatlar"
NULL_TEXT = "NULL"

INT_RANGES = {
    QVariant.Int: (-2 ** 31, 2 ** 31 - 1),
    QVariant.UInt: (0, 2 ** 32 - 1),
    QVariant.LongLong: (-2 ** 63, 2 ** 63 - 1),
    QVariant.ULongLong: (0, 2 ** 64 - 1),
}
INT_TYPES = tuple(INT_RANGES)
# Matn ko'rinishida xavfsiz tahrirlash mumkin bo'lgan turlar (ro'yxat, JSON, BLOB kirmaydi)
EDITABLE_TYPES = INT_TYPES + (QVariant.Double, QVariant.String, QVariant.Bool,
                              QVariant.Date, QVariant.DateTime, QVariant.Time)


# ----------------------------------------------------------------- conversions
def value_to_text(value, decimals=None):
    if is_null(value):
        return ""
    if isinstance(value, QDateTime):
        return value.toString(Qt.ISODateWithMs)
    if isinstance(value, (QDate, QTime)):
        return value.toString(Qt.ISODate)
    if isinstance(value, (QByteArray, bytes)):
        return f"BLOB, {len(value)} bayt"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if decimals is not None:
            return f"{value:.{decimals}f}"
        s = repr(value)
        return s[:-2] if s.endswith(".0") else s
    return str(value)


def _parse_int(text, limits):
    """Aniqlikni yo'qotmasdan butun songa o'giradi (64 bitli OSM ID'lar uchun muhim)."""
    s = text.replace(" ", "").replace(",", ".")
    try:
        n = int(s)
    except ValueError:
        f = float(s)
        if not f.is_integer():  # 1.7 ni jimgina 1 ga aylantirmaymiz
            raise ValueError(text) from None
        n = int(f)
    if not limits[0] <= n <= limits[1]:
        raise ValueError(text)
    return n


def text_to_value(field, text):
    """Matnni maydon turiga o'giradi. Bo'sh matn → NULL. Xato bo'lsa ValueError."""
    t = text.strip()
    if t == "":
        return NULL
    ft = field.type()
    if ft in INT_TYPES:
        return _parse_int(t, INT_RANGES[ft])
    if ft == QVariant.Double:
        num = float(t.replace(",", ".").replace(" ", ""))
        if not math.isfinite(num):
            raise ValueError(t)
        return num
    if ft == QVariant.Bool:
        low = t.lower()
        if low in ("1", "true", "ha", "yes", "t", "y"):
            return True
        if low in ("0", "false", "yo'q", "no", "f", "n"):
            return False
        raise ValueError(t)
    if ft == QVariant.DateTime:
        dt = QDateTime.fromString(t, Qt.ISODateWithMs)
        if not dt.isValid():
            dt = QDateTime.fromString(t, Qt.ISODate)
        if not dt.isValid():
            raise ValueError(t)
        return dt
    if ft == QVariant.Date:
        d = QDate.fromString(t, Qt.ISODate)
        if not d.isValid():
            raise ValueError(t)
        return d
    if ft == QVariant.Time:
        tm = QTime.fromString(t, Qt.ISODateWithMs)
        if not tm.isValid():
            tm = QTime.fromString(t, Qt.ISODate)
        if not tm.isValid():
            raise ValueError(t)
        return tm
    return text  # matn maydonlari — bo'shliqlarni o'zgartirmaymiz


def values_equal(a, b):
    if is_null(a) and is_null(b):
        return True
    if is_null(a) or is_null(b):
        return False
    try:
        return a == b
    except Exception:  # noqa: BLE001
        return str(a) == str(b)


def common_value(values):
    if not values:
        return NULL
    first = values[0]
    for v in values[1:]:
        if not values_equal(first, v):
            return MIXED
    return first


# ------------------------------------------------------------------ base class
class FieldEditor(QObject):
    edited = pyqtSignal(object)  # self

    def __init__(self, field, idx, label_text, readonly=False, parent=None):
        super().__init__(parent)
        self.field = field
        self.name = field.name()
        self.idx = idx
        self.readonly = readonly
        self._orig = NULL
        self._dirty = False
        self._computed = None
        self._loading = False
        self._invalid = False
        self._row_visible = True
        self._multi = False
        self.just_written = False

        self.label = QLabel(label_text)
        self.label.setToolTip(f"{self.name}  ({field.typeName()})")
        self.label.setTextInteractionFlags(Qt.NoTextInteraction)
        self.label.setMinimumWidth(40)
        self.label.setWordWrap(False)

        # QGIS'ning ko'p obyektli tahrirlashdagi standart holat tugmasi
        self.reset_btn = QgsMultiEditToolButton()
        self.reset_btn.setField(field)
        self.reset_btn.resetFieldValueTriggered.connect(self.revert)
        self.reset_btn.setFieldValueTriggered.connect(self._force_set)

        self.widget = self._create_widget()
        if isinstance(self.widget, QComboBox):
            self.widget.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.widget.setMinimumContentsLength(6)
        self.widget.setMinimumWidth(60)
        self.widget.setSizePolicy(QSizePolicy.Expanding, self.widget.sizePolicy().verticalPolicy())
        self.set_editable(True)

    # -- to implement
    def _create_widget(self):
        raise NotImplementedError

    def _show(self, value):
        """value: haqiqiy qiymat, NULL yoki MIXED."""
        raise NotImplementedError

    def _read(self):
        raise NotImplementedError

    # -- public API
    def load(self, values):
        self._orig = common_value(values)
        self._dirty = False
        self._computed = None
        self._invalid = False
        self._loading = True
        try:
            self._show(self._orig)
        finally:
            self._loading = False
        self._update_style()

    def set_value(self, value, dirty=True):
        """Dastur orqali qiymat qo'yish (shablon, nusxa, kaskad)."""
        self._loading = True
        try:
            self._show(value)
        finally:
            self._loading = False
        self._computed = None
        self._dirty = dirty and not (self._orig is not MIXED and values_equal(self._orig, value))
        self._update_style()

    def set_computed(self, text):
        """Har bir obyekt uchun alohida hisoblangan qiymat (dock saqlaydi)."""
        self._computed = text
        self._loading = True
        try:
            self._show_text_override(text)
        finally:
            self._loading = False
        self._dirty = False
        self._update_style()

    def _show_text_override(self, text):
        self._show(MIXED)

    def revert(self):
        self.load_orig()
        self.edited.emit(self)

    def load_orig(self):
        self._dirty = False
        self._computed = None
        self._invalid = False
        self._loading = True
        try:
            self._show(self._orig)
        finally:
            self._loading = False
        self._update_style()

    def mark_clean(self):
        """Ekrandagi qiymat yozildi: asl qiymat shu bo'ladi, vidjetga tegilmaydi."""
        try:
            self._orig = self._read()
        except ValueError:
            return
        self._dirty = False
        self._computed = None
        self.just_written = True
        self._update_style()

    def is_dirty(self):
        return self._dirty

    def has_computed(self):
        return self._computed is not None

    def current(self):
        """Ekrandagi qiymat (MIXED bo'lishi mumkin). ValueError ko'tarishi mumkin."""
        if not self._dirty:
            return self._orig
        return self._read()

    def pending(self):
        """{maydon: qiymat} — faqat o'zgartirilgan bo'lsa. Xato bo'lsa ValueError."""
        if not self._dirty:
            return {}
        return {self.name: self._read()}

    def set_editable(self, editable):
        self._set_enabled(editable and not self.readonly)

    def _set_enabled(self, on):
        self.widget.setEnabled(on)

    def matches(self, needle):
        n = needle.lower()
        return n in self.name.lower() or n in self.label.text().lower()

    def set_row_visible(self, visible):
        self._row_visible = visible
        self.label.setVisible(visible)
        self.widget.setVisible(visible)
        self.reset_btn.setVisible(visible and self._multi)

    def set_multi(self, multi):
        """Holat tugmasi faqat bir nechta obyekt tahrirlanayotganda ko'rinadi (QGIS kabi)."""
        self._multi = multi
        self.reset_btn.setVisible(multi and self._row_visible)

    # -- internals
    def _user_edited(self):
        if self._loading:
            return
        self._computed = None
        try:
            val = self._read()
            self._invalid = False
            self._dirty = not (self._orig is not MIXED and values_equal(self._orig, val))
        except ValueError:
            self._invalid = True
            self._dirty = True
        self._update_style()
        self.edited.emit(self)

    def _force_set(self):
        """Menyu: "Shu qiymatni barcha obyektlarga yozish"."""
        if self.readonly:
            return
        try:
            self._read()
        except ValueError:
            return
        if self._orig is MIXED and not self._dirty:
            return
        self._dirty = True
        self._update_style()
        self.edited.emit(self)

    def _update_style(self):
        changed = self._dirty or self._computed is not None
        self.reset_btn.setIsMixed(self._orig is MIXED and not changed)
        self.reset_btn.setIsChanged(changed)
        self.reset_btn.setEnabled(not self.readonly)
        self.label.setStyleSheet("color: red;" if self._invalid else "")
        self.label.setToolTip(f"{self.name}  ({self.field.typeName()})" +
                              ("\nNoto'g'ri qiymat" if self._invalid else ""))


# ------------------------------------------------------------------ text-like
class TextEditor(FieldEditor):
    def __init__(self, field, idx, label_text, readonly=False, decimals=None,
                 suggestions=None, combo=False, multiline=False, parent=None):
        self._decimals = decimals
        self._suggestions = [s for s in (suggestions or []) if s != ""]
        self._combo = combo and bool(self._suggestions)
        self._multiline = multiline
        super().__init__(field, idx, label_text, readonly, parent)

    def _create_widget(self):
        if self._multiline:
            w = QPlainTextEdit()
            w.setTabChangesFocus(True)
            fm = QFontMetrics(w.font())
            w.setFixedHeight(fm.lineSpacing() * 3 + 12)
            w.textChanged.connect(self._user_edited)
            self._line = None
            return w
        if self._combo:
            w = QComboBox()
            w.setEditable(True)
            w.setInsertPolicy(QComboBox.NoInsert)
            w.addItems(self._suggestions)
            w.setCurrentIndex(-1)
            w.completer().setFilterMode(Qt.MatchContains)
            w.completer().setCompletionMode(QCompleter.PopupCompletion)
            self._line = w.lineEdit()
            w.activated.connect(lambda _i: self._user_edited())
        else:
            w = QLineEdit()
            self._line = w
            if self._suggestions:
                comp = QCompleter(self._suggestions, w)
                comp.setFilterMode(Qt.MatchContains)
                comp.setCaseSensitivity(Qt.CaseInsensitive)
                w.setCompleter(comp)
        self._line.textEdited.connect(lambda _t: self._user_edited())
        ft = self.field.type()
        if ft in INT_TYPES:
            # QIntValidator 32 bit bilan cheklangan; chegarani _parse_int tekshiradi
            self._line.setValidator(QRegularExpressionValidator(QRegularExpression("-?[0-9]*"), self._line))
        # Double maydonlar uchun validator qo'ymaymiz: vergul ham qabul qilinadi,
        # xato bo'lsa yorliq qizil bo'ladi.
        return w

    def _set_text(self, text, placeholder):
        if self._multiline:
            self.widget.setPlainText(text)
            self.widget.setPlaceholderText(placeholder)
        else:
            if self._combo:
                self.widget.setCurrentIndex(self.widget.findText(text) if text else -1)
            self._line.setText(text)
            self._line.setPlaceholderText(placeholder)
            self._line.setCursorPosition(0)

    def _show(self, value):
        if value is MIXED:
            self._set_text("", MIXED_TEXT)
        elif is_null(value):
            self._set_text("", NULL_TEXT)
        else:
            self._set_text(value_to_text(value, self._decimals), NULL_TEXT)

    def _show_text_override(self, text):
        self._set_text("", text)

    def _text(self):
        return self.widget.toPlainText() if self._multiline else self._line.text()

    def _read(self):
        return text_to_value(self.field, self._text())

    def _set_enabled(self, on):
        self.widget.setEnabled(on)


# -------------------------------------------------------------------- checkbox
class BoolEditor(FieldEditor):
    def _create_widget(self):
        w = QCheckBox()
        w.clicked.connect(self._on_click)
        return w

    def _on_click(self):
        self.widget.setTristate(False)
        self.widget.setToolTip("")
        self._user_edited()

    def _show(self, value):
        w = self.widget
        if value is MIXED or is_null(value):
            w.setTristate(True)
            w.setCheckState(Qt.PartiallyChecked)
            w.setToolTip(MIXED_TEXT if value is MIXED else NULL_TEXT)
        else:
            w.setTristate(False)
            w.setChecked(_truthy(value))
            w.setToolTip("")

    def _read(self):
        st = self.widget.checkState()
        if st == Qt.PartiallyChecked:
            return NULL
        on = st == Qt.Checked
        ft = self.field.type()
        if ft == QVariant.Bool:
            return on
        if ft in INT_TYPES or ft == QVariant.Double:
            return 1 if on else 0
        return "true" if on else "false"


def _truthy(v):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "t", "yes", "y", "ha")
    return bool(v)


# ------------------------------------------------------------------- value map
class ValueMapEditor(FieldEditor):
    """QGIS qatlam sozlamasidagi «Value Map» vidjeti bo'lgan maydonlar uchun."""

    def __init__(self, field, idx, label_text, items, readonly=False, parent=None):
        self._items = items  # [(description, value)]
        super().__init__(field, idx, label_text, readonly, parent)

    def _create_widget(self):
        w = QComboBox()
        w.addItem("", None)
        for desc, val in self._items:
            w.addItem(str(desc), val)
        w.activated.connect(lambda _i: self._user_edited())
        return w

    def _show(self, value):
        w = self.widget
        if value is MIXED or is_null(value):
            w.setItemText(0, MIXED_TEXT if value is MIXED else NULL_TEXT)
            w.setCurrentIndex(0)
            return
        w.setItemText(0, NULL_TEXT)
        for i in range(1, w.count()):
            if str(w.itemData(i)) in (str(value), value_to_text(value)):
                w.setCurrentIndex(i)
                return
        w.addItem(str(value), value)
        w.setCurrentIndex(w.count() - 1)

    def _read(self):
        data = self.widget.currentData()
        if data is None or self.widget.currentIndex() == 0:
            return NULL
        return text_to_value(self.field, str(data))


# ---------------------------------------------------------------------- lookup
class LookupEditor(FieldEditor):
    """Kod + nom juftligini bitta ro'yxatda ko'rsatadi va ikkalasini ham yozadi."""

    def __init__(self, code_field, code_idx, name_field, label_text, lookup, readonly=False, parent=None):
        self.lookup = lookup
        self.name_field = name_field  # QgsField yoki None
        self._filter = None
        self._code = ""
        super().__init__(code_field, code_idx, label_text, readonly, parent)

    def _create_widget(self):
        w = QComboBox()
        w.setEditable(True)
        w.setInsertPolicy(QComboBox.NoInsert)
        w.setMaxVisibleItems(20)
        w.completer().setFilterMode(Qt.MatchContains)
        w.completer().setCaseSensitivity(Qt.CaseInsensitive)
        w.completer().setCompletionMode(QCompleter.PopupCompletion)
        w.activated.connect(self._on_activated)
        w.lineEdit().editingFinished.connect(self._on_editing_finished)
        w.completer().activated[str].connect(self._on_completer)
        self._fill(w)
        return w

    # populate
    def _fill(self, w=None):
        w = self.widget if w is None else w
        w.blockSignals(True)
        w.clear()
        w.addItem("", "")
        for code in self.lookup.sorted_codes():
            if self._filter and self.lookup.parent_of(code) not in ("", self._filter):
                continue
            w.addItem(self.lookup.label(code), code)
        w.blockSignals(False)

    def set_filter(self, parent_code):
        parent_code = parent_code or None
        if parent_code == self._filter:
            return
        self._filter = parent_code
        keep_loading = self._loading
        self._loading = True
        self._fill()
        self._display_code(self._code, MIXED_TEXT if self._code is MIXED else NULL_TEXT)
        self._loading = keep_loading

    def refresh_items(self):
        self._fill()
        self._display_code(self._code, MIXED_TEXT if self._code is MIXED else NULL_TEXT)

    # display
    def _display_code(self, code, placeholder):
        w = self.widget
        w.lineEdit().setPlaceholderText(placeholder)
        if code is MIXED or not code:
            w.setCurrentIndex(0)
            w.lineEdit().setText("")
            return
        i = w.findData(code)
        if i < 0:
            w.addItem(self.lookup.label(code), code)
            i = w.count() - 1
        w.setCurrentIndex(i)
        w.lineEdit().setCursorPosition(0)

    def _show(self, value):
        if value is MIXED:
            self._code = MIXED
            self._display_code(MIXED, MIXED_TEXT)
        else:
            self._code = norm_code(value)
            self._display_code(self._code, NULL_TEXT)

    def _select_index(self, i):
        self._code = self.widget.itemData(i) or ""
        self._display_code(self._code, NULL_TEXT)
        self._user_edited()

    def _on_activated(self, i):
        self._select_index(i)

    def _on_completer(self, text):
        i = self.widget.findText(text)
        if i >= 0:
            self._select_index(i)

    def _on_editing_finished(self):
        if self._loading:
            return
        text = self.widget.lineEdit().text().strip()
        if text == "":
            if self._code not in ("", MIXED):
                self._select_index(0)  # foydalanuvchi matnni o'chirdi → NULL
            return
        i = self.widget.findText(text)
        if i < 0:
            # kodni to'g'ridan-to'g'ri yozgan bo'lishi mumkin: "42"
            i = self.widget.findData(norm_code(text))
        if i > 0 and self.widget.itemData(i) != self._code:
            self._select_index(i)
        else:
            self._display_code(self._code, MIXED_TEXT if self._code is MIXED else NULL_TEXT)

    def code(self):
        """Ekrandagi kod: '' (NULL), MIXED yoki '42'."""
        return self._code

    def select_code(self, code, dirty=True):
        self.set_value(code if code else NULL, dirty)

    def _read(self):
        if self._code is MIXED:
            raise ValueError("mixed")
        return text_to_value(self.field, self._code) if self._code else NULL

    def pending(self):
        if not self._dirty:
            return {}
        val = self._read()
        out = {self.name: val}
        if self.name_field is not None:
            out[self.name_field.name()] = self.lookup.name(self._code) if self._code else NULL
            if out[self.name_field.name()] == "":
                out[self.name_field.name()] = NULL
        return out

    def matches(self, needle):
        n = needle.lower()
        return (super().matches(needle) or
                (self.name_field is not None and n in self.name_field.name().lower()))
