# -*- coding: utf-8 -*-
"""O'ng tomondagi “Atributlar” paneli."""
import json
import re
from datetime import datetime

from qgis.PyQt.QtCore import QDate, QDateTime, QEvent, QSize, Qt, QTimer, QUrl, QVariant
from qgis.PyQt.QtGui import QKeySequence, QDesktopServices
from qgis.PyQt.QtWidgets import (QAction, QApplication, QFrame, QGridLayout, QSplitter, QToolBar,
                                 QTreeWidget, QTreeWidgetItem,
                                 QHBoxLayout, QInputDialog, QLabel, QMenu, QMessageBox,
                                 QPushButton, QScrollArea, QShortcut, QSizePolicy,
                                 QStackedWidget, QToolButton, QVBoxLayout, QWidget)
from qgis.core import (QgsApplication, QgsIconUtils, QgsDistanceArea, QgsExpression,
                       QgsExpressionContext, QgsExpressionContextUtils, QgsFeatureRequest,
                       QgsFields, QgsMapLayer, QgsProject, QgsSettings, QgsUnitTypes,
                       QgsVectorDataProvider, QgsVectorLayer, QgsWkbTypes, NULL)
from qgis.gui import QgsCollapsibleGroupBox, QgsDockWidget, QgsFilterLineEdit, QgsMessageBar

from . import config as cfg
from .editors import (EDITABLE_TYPES, MIXED, BoolEditor, LookupEditor, TextEditor, ValueMapEditor,
                      text_to_value, value_to_text)
from .lookups import Lookup, is_null, natural_key, norm_code

SETTINGS = "atribut_panel"
NULL_GUID = "{2839923C-8B7D-419E-B84B-CA2FE9B80EC7}"  # QGIS ValueMap'dagi NULL belgisi


def icon(name):
    return QgsApplication.getThemeIcon(name)


class _ShortcutRoot(QWidget):
    """Panel fokusda bo'lganda QGIS bilan to'qnashadigan tugmalarni o'ziga oladi.

    Ctrl+Shift+V yoki Ctrl+1 kabi tugmalar QGIS asosiy oynasida ham band. Qt bunday
    "ikki ma'noli" yorliqda hech qaysi amalni bajarmaydi, shuning uchun ShortcutOverride
    orqali tugmani oddiy KeyPress sifatida so'rab olamiz.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.handlers = {}  # "Ctrl+1" -> slot

    def event(self, e):
        if e.type() in (QEvent.ShortcutOverride, QEvent.KeyPress):
            mods = int(e.modifiers()) & ~int(Qt.KeypadModifier)
            slot = self.handlers.get(QKeySequence(mods | e.key()).toString(QKeySequence.PortableText))
            if slot is not None:
                e.accept()
                if e.type() == QEvent.KeyPress:
                    slot()
                return True
        return super().event(e)


class AtributDock(QgsDockWidget):
    def __init__(self, iface, parent=None):
        super().__init__("Atributlar", parent)
        self.setObjectName("AtributPaneliDock")
        self.iface = iface
        self.layer = None
        self.config, config_error = cfg.load_config()
        self.profile = dict(cfg.EMPTY_PROFILE)
        self.lookups = {}
        self.editors = {}          # field name -> FieldEditor
        self.features = {}         # fid -> QgsFeature (geometriyasiz)
        self.selected_ids = []
        self.scope_ids = []
        self.computed = {}         # fid -> {field: value}  (hisoblangan, saqlanmagan)
        self._writing = False
        self._clipboard = None
        self._suppress_prompt = False
        self._children = {}
        self.groups = []

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(150)
        self._refresh_timer.timeout.connect(self._external_refresh)

        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.setInterval(700)
        self._auto_timer.timeout.connect(self._auto_apply)

        self._build_ui()
        if config_error:
            self._warn_config(config_error)
        self.iface.currentLayerChanged.connect(self.set_layer)
        self.set_layer(self.iface.activeLayer())

    # ================================================================== UI
    def _build_ui(self):
        root = _ShortcutRoot()
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # --- asboblar paneli (QGIS dock panellaridagi kabi)
        tb = QToolBar()
        try:
            tb.setIconSize(self.iface.iconSize(True))  # QGIS'dagi dock asboblar paneli o'lchami
        except (AttributeError, TypeError):
            tb.setIconSize(QSize(16, 16))
        tb.setFloatable(False)
        tb.setMovable(False)
        self.act_edit = tb.addAction(icon("/mActionToggleEditing.svg"), "Tahrirlash rejimi", self._toggle_editing)
        self.act_edit.setCheckable(True)
        self.act_save_layer = tb.addAction(icon("/mActionSaveEdits.svg"), "Qatlamdagi o'zgarishlarni saqlash",
                                           self._save_layer)
        tb.addSeparator()
        tb.addAction(icon("/mActionZoomToSelected.svg"), "Obyektga yaqinlashish", self._zoom)
        tb.addAction(icon("/mActionPanToSelected.svg"), "Obyektni markazga olish", self._pan)
        tb.addAction(icon("/mActionHighlightFeature.svg"), "Obyektni xaritada yoritish", self._flash)
        tb.addSeparator()
        self.act_copy = tb.addAction(icon("/mActionEditCopy.svg"), "Atributlarni nusxalash (Ctrl+Shift+C)", self._copy)
        self.act_paste = tb.addAction(icon("/mActionEditPaste.svg"), "Atributlarni qo'yish (Ctrl+Shift+V)", self._paste)
        self.presets_menu = QMenu(self)
        self.presets_menu.setToolTipsVisible(True)
        self.presets_menu.aboutToShow.connect(self._fill_presets_menu)
        self.btn_presets = QToolButton()
        self.btn_presets.setIcon(icon("/mActionNewBookmark.svg"))
        self.btn_presets.setToolTip("Shablonlar (Ctrl+1...9)")
        self.btn_presets.setPopupMode(QToolButton.InstantPopup)
        self.btn_presets.setMenu(self.presets_menu)
        tb.addWidget(self.btn_presets)
        tb.addSeparator()
        self.act_geom = tb.addAction(icon("/mActionMeasureArea.svg"), "Maydon va perimetrni hisoblash",
                                     self._compute_geometry)
        self.act_genid = tb.addAction(icon("/mActionCalculateField.svg"), "Identifikator yaratish",
                                      self._generate_id)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        self.btn_menu = QToolButton()
        self.btn_menu.setIcon(icon("/mActionOptions.svg"))
        self.btn_menu.setToolTip("Sozlamalar")
        self.btn_menu.setPopupMode(QToolButton.InstantPopup)
        self.btn_menu.setMenu(self._build_menu())
        tb.addWidget(self.btn_menu)
        v.addWidget(tb)

        # --- xabarlar satri (QGIS standarti)
        self.bar = QgsMessageBar()
        self.bar.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        v.addWidget(self.bar)

        body = QWidget()
        bv = QVBoxLayout(body)
        bv.setContentsMargins(4, 4, 4, 4)
        bv.setSpacing(4)

        self.search = QgsFilterLineEdit()
        self.search.setPlaceholderText("Maydon qidirish")
        self.search.setShowSearchIcon(True)
        self.search.textChanged.connect(self._filter_fields)
        bv.addWidget(self.search)

        # --- qatlam > obyektlar daraxti + atributlar
        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setMinimumHeight(48)
        self.tree.currentItemChanged.connect(self._on_tree_item)
        self.splitter.addWidget(self.tree)

        self.stack = QStackedWidget()
        empty = QWidget()
        ev = QVBoxLayout(empty)
        self.empty_lbl = QLabel()
        self.empty_lbl.setAlignment(Qt.AlignCenter)
        self.empty_lbl.setWordWrap(True)
        self.empty_lbl.setEnabled(False)
        ev.addStretch(1)
        ev.addWidget(self.empty_lbl)
        ev.addStretch(2)
        self.stack.addWidget(empty)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.form_host = QWidget()
        self.scroll.setWidget(self.form_host)
        self.stack.addWidget(self.scroll)
        self.splitter.addWidget(self.stack)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        state = QgsSettings().value(f"{SETTINGS}/splitter")
        if state:
            self.splitter.restoreState(state)
        else:
            self.splitter.setSizes([90, 600])
        self.splitter.splitterMoved.connect(
            lambda *_: QgsSettings().setValue(f"{SETTINGS}/splitter", self.splitter.saveState()))
        bv.addWidget(self.splitter, 1)

        # --- holat satri va tugmalar
        foot = QHBoxLayout()
        self.status_lbl = QLabel()
        self.status_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.btn_revert = QPushButton("Bekor qilish")
        self.btn_revert.setToolTip("O'zgarishlarni bekor qilish (Esc)")
        self.btn_revert.clicked.connect(self.revert)
        self.btn_apply = QPushButton("Qo'llash")
        self.btn_apply.setToolTip("O'zgarishlarni obyekt(lar)ga yozish (Ctrl+Enter)")
        self.btn_apply.clicked.connect(self.apply)
        foot.addWidget(self.status_lbl, 1)
        foot.addWidget(self.btn_revert)
        foot.addWidget(self.btn_apply)
        bv.addLayout(foot)
        v.addWidget(body, 1)

        self.setWidget(root)
        self._root = root
        self._update_buttons_mode()

        # --- klaviatura
        def sc(seq, slot, override=False):
            if override:
                root.handlers[seq] = slot
            s = QShortcut(QKeySequence(seq), root)
            s.setContext(Qt.WidgetWithChildrenShortcut)
            s.activated.connect(slot)
            return s
        sc("Ctrl+Return", self.apply)
        sc("Ctrl+Enter", self.apply)
        sc("Escape", lambda: self.revert() if self._has_changes() else None)
        sc("Alt+Right", lambda: self._step(1))
        sc("Alt+Left", lambda: self._step(-1))
        # QGIS'da ham band bo'lishi mumkin bo'lgan tugmalar
        sc("Ctrl+Shift+C", self._copy, override=True)
        sc("Ctrl+Shift+V", self._paste, override=True)
        sc("Ctrl+F", lambda: (self.search.setFocus(), self.search.selectAll()), override=True)
        for n in range(1, 10):
            sc(f"Ctrl+{n}", lambda n=n: self._apply_preset_by_number(n), override=True)

    def _update_buttons_mode(self):
        manual = not self.act_auto.isChecked()
        self.btn_apply.setVisible(manual)
        self.btn_revert.setVisible(manual)

    def _build_menu(self):
        m = QMenu(self)
        s = QgsSettings()
        self.act_auto = QAction("O'zgarishlarni avtomatik yozish", m)
        self.act_auto.setCheckable(True)
        self.act_auto.setChecked(s.value(f"{SETTINGS}/auto_apply_v2", True, type=bool))
        self.act_auto.toggled.connect(lambda on: QgsSettings().setValue(f"{SETTINGS}/auto_apply_v2", on))
        self.act_auto.toggled.connect(lambda _on: self._update_buttons_mode())
        m.addAction(self.act_auto)
        self.act_ask = QAction("Avtomatik qo'llash o'chiq bo'lsa: tanlov o'zgarganda so'rash", m)
        self.act_ask.setCheckable(True)
        self.act_ask.setChecked(s.value(f"{SETTINGS}/ask_on_change_v2", False, type=bool))
        self.act_ask.toggled.connect(lambda on: QgsSettings().setValue(f"{SETTINGS}/ask_on_change_v2", on))
        m.addAction(self.act_ask)
        self.act_hide_empty = QAction("Bo'sh (NULL) maydonlarni yashirish", m)
        self.act_hide_empty.setCheckable(True)
        self.act_hide_empty.toggled.connect(lambda _on: self._filter_fields(self.search.text()))
        m.addAction(self.act_hide_empty)
        m.addSeparator()
        m.addAction(icon("/mActionRefresh.svg"), "Tasnif ro'yxatlarini qayta yig'ish", self._rebuild_lookups)
        m.addAction(icon("/mActionFileOpen.svg"), "Sozlamalar faylini ochish (config.json)", self._open_config)
        m.addAction(icon("/mActionReload.svg"), "Sozlamalarni qayta yuklash", self.reload_config)
        m.addSeparator()
        m.addAction(icon("/mActionHelpContents.svg"), "Klaviatura yorliqlari", self._show_help)
        return m

    # ============================================================ layer
    def _connect_layer(self, layer, on):
        try:
            layer.id()
        except RuntimeError:  # qatlam allaqachon o'chirilgan
            return
        pairs = [
            (layer.selectionChanged, self._on_selection_changed),
            (layer.editingStarted, self._update_edit_state),
            (layer.editingStopped, self._on_editing_stopped),
            (layer.beforeCommitChanges, self._before_commit),
            (layer.attributeValueChanged, self._on_attr_changed),
            (layer.featuresDeleted, self._on_features_deleted),
            (layer.updatedFields, self._on_fields_changed),
            (layer.willBeDeleted, self._on_layer_deleted),
            (layer.nameChanged, self._refresh_titles),
            (layer.layerModified, self._update_edit_state),
            (layer.afterCommitChanges, self._update_edit_state),
        ]
        for sig, slot in pairs:
            try:
                sig.connect(slot) if on else sig.disconnect(slot)
            except (TypeError, RuntimeError):
                pass

    def set_layer(self, layer):
        if layer is self.layer and layer is not None:
            return
        if self.layer is not None:
            self._maybe_save()
            self._connect_layer(self.layer, False)
        self.layer = layer if isinstance(layer, QgsVectorLayer) and layer.isValid() else None
        self.features, self.selected_ids, self.scope_ids, self.computed = {}, [], [], {}
        if self.layer is None:
            self._clear_form()
            self._update_edit_state()
            self._show_empty("Vektor qatlamni tanlang (Qatlamlar panelida)." if layer is None or
                             layer.type() != QgsMapLayer.VectorLayer else "Bu qatlam vektor emas.")
            return
        self._connect_layer(self.layer, True)
        self.profile = cfg.profile_for_layer(self.config, self.layer)
        self._build_form()
        self._update_edit_state()
        self._on_selection_changed()

    def _on_layer_deleted(self):
        # qatlam o'chirilmoqda - signallar avtomatik uziladi
        self.layer = None
        self.features, self.selected_ids, self.scope_ids, self.computed = {}, [], [], {}
        self._clear_form()
        self._update_edit_state()
        self._show_empty("Vektor qatlamni tanlang.")

    def _warn_config(self, error):
        self.bar.pushWarning("config.json", f"Faylda xato bor, standart sozlama ishlatildi: {error}")

    def reload_config(self):
        self.config, error = cfg.load_config()
        lyr = self.layer
        if lyr is not None:
            self._maybe_save()
            self._connect_layer(lyr, False)
            self.layer = None
            self.set_layer(lyr)
        if error:
            self._warn_config(error)
        else:
            self.bar.pushInfo("", "Sozlamalar qayta yuklandi.")

    def _open_config(self):
        path = cfg.ensure_user_config()
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        self.bar.pushInfo("", f"Sozlamalar: {path} - tahrirlab saqlang, so'ng “Sozlamalarni qayta yuklash”.")

    # ============================================================ form
    def _clear_form(self):
        for ed in self.editors.values():
            ed.deleteLater()
        self.editors = {}
        self.lookups = {}
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self.form_host = QWidget()
        self.scroll.setWidget(self.form_host)
        self.groups = []

    def _build_form(self):
        self._clear_form()
        layer, prof = self.layer, self.profile
        fields = layer.fields()
        names = fields.names()

        # tasnif lug'atlari
        specs = [s for s in prof.get("lookups", []) if s.get("code_field") in names]
        by_id = {s["id"]: s for s in specs}
        for s in specs:
            lk = Lookup(s)
            if lk.name_field and lk.name_field not in names:
                lk.name_field = None
            par = by_id.get(s.get("parent"))
            if par:
                lk.parent_code_field = par["code_field"]
            lk.build(layer)
            self.lookups[s["code_field"]] = lk
        covered = {lk.name_field for lk in self.lookups.values() if lk.name_field}

        # guruhlar
        groups, listed = [], set()
        for g in prof.get("groups", []):
            flds = [n for n in g.get("fields", []) if n in names and n not in listed]
            listed.update(flds)
            if flds:
                groups.append((g.get("name", ""), flds, bool(g.get("collapsed"))))
        rest = [n for n in names if n not in listed and n not in covered]
        if rest:
            groups.append(("Boshqa maydonlar" if groups else "Atributlar", rest, False))

        lay = QVBoxLayout(self.form_host)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)
        pname = prof.get("name") or "generic"
        for title, flds, collapsed in groups:
            box = QgsCollapsibleGroupBox(title)
            box.setObjectName(f"atribut_panel_{pname}_{title}")
            box.setCollapsed(collapsed)
            grid = QGridLayout(box)
            grid.setContentsMargins(6, 4, 2, 4)
            grid.setHorizontalSpacing(6)
            grid.setVerticalSpacing(4)
            grid.setColumnStretch(1, 1)
            rows = []
            for r, n in enumerate(flds):
                ed = self._make_editor(n)
                ed.edited.connect(self._on_edited)
                self.editors[n] = ed
                grid.addWidget(ed.label, r, 0, Qt.AlignLeft | Qt.AlignVCenter)
                grid.addWidget(ed.widget, r, 1)
                grid.addWidget(ed.reset_btn, r, 2)
                rows.append(ed)
            lay.addWidget(box)
            self.groups.append((box, rows))
            box.collapsedStateChanged.connect(lambda _c: self._filter_fields(self.search.text()))
        lay.addStretch(1)

        # yorliqlar ustuni - barcha guruhlarda bir xil kenglik
        if self.editors:
            fm = next(iter(self.editors.values())).label.fontMetrics()
            lw = min(150, max(fm.horizontalAdvance(e.label.text()) for e in self.editors.values()) + 10)
            for e in self.editors.values():
                e.label.setFixedWidth(lw)

        # bog'liq ro'yxatlar
        self._children = {}
        for code_field, lk in self.lookups.items():
            if lk.parent_code_field and lk.parent_code_field in self.editors:
                self._children.setdefault(lk.parent_code_field, []).append(code_field)

        gen = prof.get("id_generator") or {}
        geo = prof.get("geometry") or {}
        self.act_genid.setVisible(bool(gen.get("field") in names and gen.get("pattern")))
        self.act_geom.setVisible(layer.geometryType() == QgsWkbTypes.PolygonGeometry and
                                 any(geo.get(k) in names for k in ("area_field", "perimeter_field")))
        if gen.get("field"):
            self.act_genid.setToolTip(f"Yangi “{gen['field']}” yaratish  ({gen.get('pattern', '')})")
        self._filter_fields(self.search.text())

    def _label_for(self, name, field):
        return self.profile.get("labels", {}).get(name) or field.alias() or name

    def _make_editor(self, name):
        layer, prof = self.layer, self.profile
        fields = layer.fields()
        idx = fields.indexOf(name)
        field = fields.at(idx)
        label = self._label_for(name, field)
        caps = layer.dataProvider().capabilities()
        readonly = (name in prof.get("readonly", []) or idx in layer.primaryKeyAttributes() or
                    fields.fieldOrigin(idx) in (QgsFields.OriginJoin, QgsFields.OriginExpression) or
                    field.type() not in EDITABLE_TYPES or
                    not (caps & QgsVectorDataProvider.ChangeAttributeValues) or layer.readOnly())

        if name in self.lookups:
            lk = self.lookups[name]
            nf = fields.field(lk.name_field) if lk.name_field else None
            return LookupEditor(field, idx, nf, label, lk, readonly)

        if name in prof.get("checkbox", []) or field.type() == QVariant.Bool:
            return BoolEditor(field, idx, label, readonly)

        setup = layer.editorWidgetSetup(idx)
        if setup.type() == "ValueMap":
            items = []
            m = setup.config().get("map")
            entries = m if isinstance(m, list) else [m] if isinstance(m, dict) else []
            for d in entries:
                for desc, val in d.items():
                    if val != NULL_GUID:
                        items.append((desc, val))
            if items:
                return ValueMapEditor(field, idx, label, items, readonly)

        multiline = name in prof.get("multiline", [])
        decimals = prof.get("decimals", {}).get(name)
        suggestions, combo = [], False
        ft = field.type()
        if (not readonly and not multiline and name not in prof.get("no_suggest", []) and
                ft not in (QVariant.Double, QVariant.DateTime, QVariant.Date, QVariant.Time)):
            try:
                uniq = layer.uniqueValues(idx, 201)
            except Exception:  # noqa: BLE001
                uniq = set()
            vals = sorted({value_to_text(u) for u in uniq if not is_null(u)}, key=natural_key)
            if len(uniq) <= 200:
                suggestions = vals
                combo = len(vals) <= 25
        return TextEditor(field, idx, label, readonly, decimals, suggestions, combo, multiline)

    def _filter_fields(self, text):
        text = (text or "").strip()
        hide_empty = self.act_hide_empty.isChecked()
        for box, rows in getattr(self, "groups", []):
            shown = set()
            for ed in rows:
                vis = not text or ed.matches(text)
                if vis and hide_empty and not ed.is_dirty() and not ed.has_computed():
                    vis = not is_null(ed._orig)
                if vis:
                    shown.add(ed)
            box.setVisible(bool(shown))
            if text and shown and box.isCollapsed():
                box.setCollapsed(False)
            # Yopiq guruh ichidagilarni ko'rsatmaymiz, aks holda ular sarlavha ustiga chiqadi
            collapsed = box.isCollapsed()
            for ed in rows:
                ed.set_row_visible(ed in shown and not collapsed)

    def _rebuild_lookups(self):
        if not self.layer:
            return
        for lk in self.lookups.values():
            lk.build(self.layer)
        for name, ed in self.editors.items():
            if isinstance(ed, LookupEditor):
                ed.refresh_items()
        self.bar.pushInfo("", "Tasnif ro'yxatlari yangilandi.")

    # ============================================================ selection
    def _show_empty(self, text):
        self.empty_lbl.setText(text)
        self.stack.setCurrentIndex(0)
        self.tree.blockSignals(True)
        self.tree.clear()
        self.tree.blockSignals(False)
        self._update_footer()

    def _maybe_save(self):
        """Saqlanmagan o'zgarishlar bo'lsa - so'raydi yoki avtomatik qo'llaydi."""
        if self._suppress_prompt or not self._has_changes() or self.layer is None:
            return
        if self.act_auto.isChecked() or not self.act_ask.isChecked():
            self._auto_timer.stop()
            self.apply(silent=True)
            return
        n = len(self.scope_ids)
        r = QMessageBox.question(
            self, "Atribut Paneli",
            f"{n} ta obyekt uchun saqlanmagan o'zgarishlar bor. Qo'llansinmi?",
            QMessageBox.Apply | QMessageBox.Discard, QMessageBox.Apply)
        if r == QMessageBox.Apply:
            self.apply()

    def _on_selection_changed(self, *args):
        if self.layer is None:
            return
        self._maybe_save()
        ids = sorted(self.layer.selectedFeatureIds())
        self.selected_ids = ids
        self.computed = {}
        if not ids:
            self.features = {}
            self.scope_ids = []
            self._show_empty("Obyekt tanlanmagan.\nXaritada bir yoki bir nechta obyektni tanlang.")
            return
        self._fetch(ids)
        self._fill_tree()
        self.scope_ids = list(ids)
        self.stack.setCurrentIndex(1)
        self._load_editors()

    def _fetch(self, ids):
        req = QgsFeatureRequest().setFilterFids(list(ids)).setFlags(QgsFeatureRequest.NoGeometry)
        self.features = {f.id(): f for f in self.layer.getFeatures(req)}
        self.selected_ids = [i for i in ids if i in self.features]

    def _title_expression(self):
        """(ifoda, kontekst) — ifoda bo'lmasa yoki xato bo'lsa (None, None)."""
        text = self.profile.get("title_expression") or self.layer.displayExpression()
        expr = QgsExpression(text) if text else None
        if expr is None or expr.hasParserError():
            return None, None
        ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(self.layer))
        expr.prepare(ctx)
        return expr, ctx

    def _root_title(self):
        return f"{self.layer.name()}  [{len(self.selected_ids)}]"

    def _refresh_titles(self, *_args):
        """Atribut yoki qatlam nomi o'zgargach daraxtdagi yozuvlarni yangilaydi."""
        root = self.tree.topLevelItem(0)
        if root is None or self.layer is None:
            return
        root.setText(0, self._root_title())
        expr, ctx = self._title_expression()
        for i in range(root.childCount()):
            item = root.child(i)
            feat = self.features.get(item.data(0, Qt.UserRole))
            if feat is not None:
                item.setText(0, self._feature_title(feat, expr, ctx))

    def _feature_title(self, f, expr, ctx):
        if expr is not None:
            ctx.setFeature(f)
            val = expr.evaluate(ctx)
            if not expr.hasEvalError() and not is_null(val) and str(val).strip():
                return str(val)
        return f"#{f.id()}"

    def _fill_tree(self):
        t = self.tree
        t.blockSignals(True)
        t.clear()
        ids = self.selected_ids
        expr, ctx = self._title_expression()
        root = QTreeWidgetItem([self._root_title()])
        root.setData(0, Qt.UserRole, None)
        root.setIcon(0, QgsIconUtils.iconForLayer(self.layer))
        root.setToolTip(0, "Barcha tanlangan obyektlarni birga tahrirlash")
        f = root.font(0)
        f.setBold(True)
        root.setFont(0, f)
        t.addTopLevelItem(root)
        for fid in ids[:2000]:
            it = QTreeWidgetItem([self._feature_title(self.features[fid], expr, ctx)])
            it.setData(0, Qt.UserRole, fid)
            it.setToolTip(0, f"fid {fid}")
            root.addChild(it)
        if len(ids) > 2000:
            more = QTreeWidgetItem([f"... yana {len(ids) - 2000} ta"])
            more.setFlags(Qt.NoItemFlags)
            root.addChild(more)
        root.setExpanded(True)
        t.setCurrentItem(root if len(ids) > 1 else root.child(0))
        t.blockSignals(False)

    def _on_tree_item(self, item, _prev=None):
        if item is None or self.layer is None:
            return
        self._maybe_save()
        fid = item.data(0, Qt.UserRole)
        self.scope_ids = list(self.selected_ids) if fid is None else [fid]
        self.computed = {}
        self._load_editors()
        if fid is not None:
            self.iface.mapCanvas().flashFeatureIds(self.layer, [fid])

    def _step(self, d):
        root = self.tree.topLevelItem(0)
        if root is None or root.childCount() < 2:
            return
        cur = self.tree.currentItem()
        n = min(root.childCount(), 2000)
        i = root.indexOfChild(cur) if cur is not root else (-1 if d > 0 else 0)
        self.tree.setCurrentItem(root.child((i + d) % n))

    def _load_editors(self, keep_dirty=False, skip_clean_marked=False):
        feats = [self.features[f] for f in self.scope_ids if f in self.features]
        for ed in self.editors.values():
            ed.set_multi(len(feats) > 1)
            if keep_dirty and (ed.is_dirty() or ed.has_computed()):
                continue
            if skip_clean_marked and ed.just_written:
                ed.just_written = False
                continue
            ed.load([f.attribute(ed.idx) for f in feats])
        self._sync_filters()
        self._update_edit_state()
        self._filter_fields(self.search.text())
        self._update_footer()

    def _sync_filters(self):
        for parent, kids in getattr(self, "_children", {}).items():
            code = self.editors[parent].code()
            for k in kids:
                if k in self.editors:
                    self.editors[k].set_filter(code if code and code is not MIXED else None)

    # ============================================================ editing
    def _on_edited(self, ed):
        if isinstance(ed, LookupEditor):
            self._cascade(ed)
        self._update_footer()
        if self.act_auto.isChecked():
            self._auto_timer.start()

    def _cascade(self, ed):
        code = ed.code()
        # ota tanlandi → bolalarni filtrlash, mos kelmaganini tozalash
        for k in self._children.get(ed.name, []):
            child = self.editors.get(k)
            if child is None:
                continue
            child.set_filter(code if code and code is not MIXED else None)
            if not code or code is MIXED:
                continue
            ccode = child.code()
            if ccode is MIXED:
                codes = {norm_code(self.features[f].attribute(child.idx)) for f in self.scope_ids}
            else:
                codes = {ccode}
            bad = any(c and child.lookup.parent_of(c) not in ("", code) for c in codes)
            if bad:
                child.select_code("", dirty=True)
        # bola tanlandi → otani avtomatik o'rnatish
        lk = ed.lookup
        if lk.parent_code_field and code and code is not MIXED:
            parent = self.editors.get(lk.parent_code_field)
            p = lk.parent_of(code)
            if parent is not None and p and parent.code() != p:
                parent.select_code(p, dirty=True)
                for k in self._children.get(parent.name, []):
                    if k in self.editors:
                        self.editors[k].set_filter(p)

    def _has_changes(self):
        return bool(self.computed) or any(ed.is_dirty() for ed in self.editors.values())

    def _update_footer(self):
        dirty = [ed for ed in self.editors.values() if ed.is_dirty() or ed.has_computed()]
        invalid = [ed for ed in self.editors.values() if ed._invalid]
        n = len(self.scope_ids)
        if invalid:
            self.status_lbl.setText("Noto'g'ri qiymat: " + ", ".join(e.label.text() for e in invalid))
        elif dirty:
            self.status_lbl.setText(f"O'zgargan maydonlar: {len(dirty)}")
        elif n > 1:
            self.status_lbl.setText(f"Tanlangan obyektlar: {n}")
        elif n == 1:
            self.status_lbl.setText(f"fid: {self.scope_ids[0]}")
        else:
            self.status_lbl.setText("")
        self.btn_apply.setEnabled(bool(dirty) and not invalid)
        self.btn_revert.setEnabled(bool(dirty))
        self.btn_apply.setDefault(bool(dirty))

    def revert(self):
        self.computed = {}
        for ed in self.editors.values():
            ed.load_orig()
        self._sync_filters()
        self._filter_fields(self.search.text())
        self._update_footer()

    def _auto_apply(self):
        if self._has_changes() and not any(ed._invalid for ed in self.editors.values()):
            self.apply(silent=True)

    def _auto_apply_pending(self):
        """Taymer kutilayotgan bo'lsa, uni kutmasdan yozadi (plagin o'chirilayotganda)."""
        if self._auto_timer.isActive():
            self._auto_timer.stop()
            self._auto_apply()

    def _before_commit(self, *args):
        """QGIS'da qatlam saqlanayotganda - panelda yozilmay qolgan narsa bo'lsa, avval yozamiz."""
        self._auto_timer.stop()
        if self._has_changes() and not self._writing:
            self.apply(silent=True)

    def _now_value(self, field):
        if field.type() == QVariant.DateTime:
            return QDateTime.currentDateTime()
        if field.type() == QVariant.Date:
            return QDate.currentDate()
        return datetime.now().astimezone().isoformat(timespec="milliseconds")

    def apply(self, silent=False):
        """O'zgarishlarni qatlamning tahrir buferiga yozadi (bitta Undo qadami)."""
        layer = self.layer
        if layer is None or not self.scope_ids:
            return False
        changes = {}
        for ed in self.editors.values():
            try:
                changes.update(ed.pending())
            except ValueError:
                ed.widget.setFocus()
                self.bar.pushWarning("", f"“{ed.label.text()}” maydonida noto'g'ri qiymat.")
                return False
        if not changes and not self.computed:
            return True

        fields = layer.fields()
        scope = list(self.scope_ids)

        # takrorlanmasligi kerak bo'lgan maydonlar
        for uf in self.profile.get("unique", []):
            if uf not in changes or is_null(changes[uf]):
                continue
            if silent:
                dup = None if len(scope) > 1 else self._find_duplicate(uf, changes[uf], scope)
                if len(scope) > 1 or dup is not None:
                    self.bar.pushWarning("", f"“{uf}” = {changes[uf]} takrorlanmoqda"
                                          + (f" (fid {dup})" if dup is not None else f" ({len(scope)} ta obyektda)"))
                continue
            if len(scope) > 1:
                r = QMessageBox.warning(self, "Atribut Paneli",
                                        f"“{uf}” noyob bo'lishi kerak, lekin bir xil qiymat {len(scope)} ta "
                                        f"obyektga yoziladi. Davom etilsinmi?",
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if r != QMessageBox.Yes:
                    return False
            else:
                dup = self._find_duplicate(uf, changes[uf], scope)
                if dup is not None:
                    r = QMessageBox.warning(self, "Atribut Paneli",
                                            f"“{uf}” = {changes[uf]} qiymati allaqachon mavjud (fid {dup}). "
                                            f"Baribir yozilsinmi?",
                                            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                    if r != QMessageBox.Yes:
                        return False

        for af in self.profile.get("auto_now", []):
            if af in fields.names() and af not in changes:
                changes[af] = self._now_value(fields.field(af))

        if not layer.isEditable():
            if not layer.startEditing():
                self.bar.pushCritical("", "Qatlamni tahrirlash rejimiga o'tkazib bo'lmadi.")
                return False

        base = {fields.indexOf(k): v for k, v in changes.items() if fields.indexOf(k) >= 0}
        targets = list(dict.fromkeys(scope + list(self.computed)))
        self._writing = True
        ok = True
        layer.beginEditCommand(f"Atribut paneli: {len(targets)} ta obyekt")
        try:
            for fid in targets:
                attrs = dict(base) if fid in scope else {}
                for k, v in self.computed.get(fid, {}).items():
                    i = fields.indexOf(k)
                    if i >= 0:
                        attrs[i] = v
                if attrs and not layer.changeAttributeValues(fid, attrs):
                    ok = False
        except Exception:
            layer.destroyEditCommand()
            self._writing = False
            raise
        if ok:
            layer.endEditCommand()
        else:
            layer.destroyEditCommand()
        self._writing = False

        if not ok:
            self.bar.pushCritical("", "Ba'zi qiymatlarni yozib bo'lmadi.")
            return False

        # yangi kodlar lug'atga qo'shilsin
        for ed in self.editors.values():
            if isinstance(ed, LookupEditor) and ed.is_dirty() and ed.code() and ed.code() is not MIXED:
                ed.lookup.entries.setdefault(ed.code(), {"name": "", "parent": ""})

        self.computed = {}
        self._fetch(self.selected_ids)
        # Yozilgan maydonlar ekranda qanday bo'lsa shunday qoladi (kursor sakramaydi),
        # qolganlari (masalan updated_at) qayta o'qiladi.
        for ed in self.editors.values():
            if ed.is_dirty():
                ed.mark_clean()
        self._load_editors(keep_dirty=False, skip_clean_marked=True)
        self._refresh_titles()
        if silent:
            self.status_lbl.setText("Yozildi. Qatlam hali saqlanmagan.")
        else:
            self.bar.pushSuccess("", f"{len(targets)} ta obyekt yangilandi. Qatlamni saqlashni unutmang.")
        return True

    def _find_duplicate(self, field_name, value, exclude):
        expr = f"{QgsExpression.quotedColumnRef(field_name)} = {QgsExpression.quotedValue(value)}"
        req = QgsFeatureRequest().setFilterExpression(expr).setFlags(QgsFeatureRequest.NoGeometry)
        req.setSubsetOfAttributes([])
        for f in self.layer.getFeatures(req):
            if f.id() not in exclude:
                return f.id()
        return None

    # ============================================================ external changes
    def _on_attr_changed(self, *args):
        if not self._writing:
            self._refresh_timer.start()

    def _external_refresh(self):
        if self.layer is None or not self.selected_ids:
            return
        self._fetch(self.selected_ids)
        self.scope_ids = [f for f in self.scope_ids if f in self.features]
        self._load_editors(keep_dirty=True)
        self._refresh_titles()

    def _on_features_deleted(self, *args):
        self._suppress_prompt = True
        try:
            self._on_selection_changed()
        finally:
            self._suppress_prompt = False

    def _on_fields_changed(self):
        if self.layer is not None:
            QTimer.singleShot(0, self._rebuild_after_fields)

    def _rebuild_after_fields(self):
        if self.layer is None:
            return
        self.profile = cfg.profile_for_layer(self.config, self.layer)
        self._build_form()
        self._suppress_prompt = True
        try:
            self._on_selection_changed()
        finally:
            self._suppress_prompt = False

    def _on_editing_stopped(self):
        self._update_edit_state()
        self._external_refresh()

    # ============================================================ editing state
    def _update_edit_state(self):
        layer = self.layer
        has = layer is not None
        for a in (self.act_edit, self.act_copy, self.act_paste, self.act_geom, self.act_genid):
            a.setEnabled(has)
        self.btn_presets.setEnabled(has)
        self.search.setEnabled(has)
        if not has:
            self.act_save_layer.setEnabled(False)
            return
        editing = layer.isEditable()
        self.act_edit.blockSignals(True)
        self.act_edit.setChecked(editing)
        self.act_edit.blockSignals(False)
        self.act_save_layer.setEnabled(editing and layer.isModified())
        caps = layer.dataProvider().capabilities()
        ro = layer.readOnly() or not (caps & QgsVectorDataProvider.ChangeAttributeValues)
        if ro and not getattr(self, "_ro_warned", None) == layer.id():
            self._ro_warned = layer.id()
            self.bar.pushWarning("", "Bu qatlam faqat o'qish uchun.")

    def _toggle_editing(self):
        if self.layer is None:
            return
        if self.iface.activeLayer() is not self.layer:
            self.iface.setActiveLayer(self.layer)
        if self.layer.isEditable():
            # Kutilayotgan qiymat avval buferga tushsin, aks holda taymer rejimni qayta yoqib yuboradi
            self._maybe_save()
        self.iface.actionToggleEditing().trigger()
        self._update_edit_state()

    def _save_layer(self):
        if self.layer is None:
            return
        if self._has_changes() and not self.apply():
            self._update_edit_state()
            return
        if self.iface.activeLayer() is not self.layer:
            self.iface.setActiveLayer(self.layer)
        self.iface.actionSaveActiveLayerEdits().trigger()
        self._update_edit_state()

    # ============================================================ map
    def _zoom(self):
        if self.layer and self.scope_ids:
            self.iface.mapCanvas().zoomToFeatureIds(self.layer, self.scope_ids)

    def _pan(self):
        if self.layer and self.scope_ids:
            self.iface.mapCanvas().panToFeatureIds(self.layer, self.scope_ids)

    def _flash(self):
        if self.layer and self.scope_ids:
            self.iface.mapCanvas().flashFeatureIds(self.layer, self.scope_ids)

    # ============================================================ copy / paste
    def _editable_values(self, skip_unique=False):
        out = {}
        uniq = set(self.profile.get("unique", [])) if skip_unique else set()
        idgen = (self.profile.get("id_generator") or {}).get("field")
        no_copy = set(self.profile.get("no_copy", [])) if skip_unique else set()
        for name, ed in self.editors.items():
            if ed.readonly or name in uniq or name in no_copy or (skip_unique and name == idgen):
                continue
            try:
                v = ed.current()
            except ValueError:
                continue
            if v is MIXED or ed.has_computed():
                continue
            out[name] = None if is_null(v) else value_to_text(v)
        return out

    def _copy(self):
        if not self.scope_ids:
            return
        vals = self._editable_values(skip_unique=True)
        self._clipboard = vals
        QApplication.clipboard().setText(json.dumps({"_atribut_panel": 1, "values": vals}, ensure_ascii=False))
        self.bar.pushInfo("", f"{len(vals)} ta maydon nusxalandi.")

    def _paste(self):
        vals = None
        try:
            data = json.loads(QApplication.clipboard().text())
            if isinstance(data, dict) and data.get("_atribut_panel"):
                vals = data.get("values")
        except (ValueError, TypeError):
            pass
        if vals is None:
            vals = self._clipboard
        if not vals or not isinstance(vals, dict):
            self.bar.pushWarning("", "Avval obyekt atributlarini nusxalang.")
            return
        n = self._set_texts(vals)
        self.bar.pushInfo("", f"{n} ta maydon qo'yildi.")

    def _set_texts(self, vals):
        n = 0
        for name, text in vals.items():
            ed = self.editors.get(name)
            if ed is None or ed.readonly:
                continue
            try:
                v = NULL if text is None else text_to_value(ed.field, str(text))
            except ValueError:
                continue
            ed.set_value(v, dirty=True)
            n += 1
        # Qo'lda tanlangandagidek: sinf2 qo'yilsa sinf1 to'ladi, mos kelmagan sinf2 tozalanadi.
        # Avval otalar, keyin bolalar.
        touched = [self.editors[k] for k in vals if isinstance(self.editors.get(k), LookupEditor)]
        for ed in sorted(touched, key=lambda e: e.name not in self._children):
            if not ed.readonly:
                self._cascade(ed)
        self._sync_filters()
        self._filter_fields(self.search.text())
        self._update_footer()
        if self.act_auto.isChecked():
            self._auto_timer.start()
        return n

    # ============================================================ presets
    def _preset_key(self):
        name = self.profile.get("name") or (self.layer.name() if self.layer else "")
        return f"{SETTINGS}/presets/{name}"

    def _load_presets(self):
        raw = QgsSettings().value(self._preset_key(), "{}")
        try:
            d = json.loads(raw) if isinstance(raw, str) else {}
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}

    def _store_presets(self, d):
        QgsSettings().setValue(self._preset_key(), json.dumps(d, ensure_ascii=False))

    def _fill_presets_menu(self):
        m = self.presets_menu
        m.clear()
        presets = self._load_presets()
        if not presets:
            a = m.addAction("Shablonlar yo'q")
            a.setEnabled(False)
        for i, (name, vals) in enumerate(presets.items(), 1):
            # Yorliq faqat matn sifatida: setShortcut() paneldagi QShortcut bilan to'qnashadi
            a = m.addAction(f"{name}\tCtrl+{i}" if i <= 9 else name)
            a.setToolTip(", ".join(f"{k}={v}" for k, v in vals.items()))
            a.triggered.connect(lambda _c=False, n=name: self._apply_preset(n))
        m.addSeparator()
        m.addAction(icon("/mActionAdd.svg"), "Joriy qiymatlardan shablon saqlash…", self._save_preset)
        if presets:
            dm = m.addMenu(icon("/mActionDeleteSelected.svg"), "Shablonni o'chirish")
            for name in presets:
                dm.addAction(name, lambda n=name: self._delete_preset(n))

    def _apply_preset(self, name):
        vals = self._load_presets().get(name)
        if vals and self.scope_ids:
            n = self._set_texts(vals)
            self.bar.pushInfo("", f"“{name}” shabloni: {n} ta maydon to'ldirildi.")

    def _apply_preset_by_number(self, n):
        names = list(self._load_presets())
        if 0 < n <= len(names):
            self._apply_preset(names[n - 1])

    def _save_preset(self):
        if not self.scope_ids:
            return
        dirty = {}
        for name, ed in self.editors.items():
            if ed.is_dirty() and not ed.readonly:
                try:
                    v = ed.current()
                except ValueError:
                    continue
                dirty[name] = None if is_null(v) else value_to_text(v)
        vals = dirty or {k: v for k, v in self._editable_values(skip_unique=True).items() if v is not None}
        if not vals:
            self.bar.pushWarning("", "Shablon uchun qiymat yo'q.")
            return
        labels = "\n".join(f"  • {self.editors[k].label.text()}: {v if v is not None else 'NULL'}"
                           for k, v in vals.items())
        name, ok = QInputDialog.getText(self, "Shablon saqlash",
                                        f"Shablon nomi.\nQuyidagi maydonlar saqlanadi:\n{labels}")
        if not ok or not name.strip():
            return
        d = self._load_presets()
        d[name.strip()] = vals
        self._store_presets(d)
        self.bar.pushSuccess("", f"“{name.strip()}” shabloni saqlandi.")

    def _delete_preset(self, name):
        d = self._load_presets()
        d.pop(name, None)
        self._store_presets(d)

    # ============================================================ geometry
    def _compute_geometry(self):
        layer = self.layer
        if layer is None or not self.scope_ids:
            return
        geo = self.profile.get("geometry") or {}
        names = layer.fields().names()
        af = geo.get("area_field") if geo.get("area_field") in names else None
        pf = geo.get("perimeter_field") if geo.get("perimeter_field") in names else None
        dec = self.profile.get("decimals", {})

        da = QgsDistanceArea()
        da.setSourceCrs(layer.crs(), QgsProject.instance().transformContext())
        ell = QgsProject.instance().ellipsoid()
        da.setEllipsoid(ell if ell and ell != "NONE" else "EPSG:7030")
        aunit = {"ha": QgsUnitTypes.AreaHectares, "m2": QgsUnitTypes.AreaSquareMeters,
                 "km2": QgsUnitTypes.AreaSquareKilometers}.get(geo.get("area_unit", "ha"), QgsUnitTypes.AreaHectares)
        lunit = {"m": QgsUnitTypes.DistanceMeters, "km": QgsUnitTypes.DistanceKilometers}.get(
            geo.get("perimeter_unit", "m"), QgsUnitTypes.DistanceMeters)

        res = {}
        req = QgsFeatureRequest().setFilterFids(self.scope_ids).setNoAttributes()
        for f in layer.getFeatures(req):
            g = f.geometry()
            if g is None or g.isEmpty():
                continue
            vals = {}
            if af:
                a = da.convertAreaMeasurement(da.measureArea(g), aunit)
                vals[af] = round(a, dec.get(af, 4))
            if pf:
                p = da.convertLengthMeasurement(da.measurePerimeter(g), lunit)
                vals[pf] = round(p, dec.get(pf, 2))
            res[f.id()] = vals
        if not res:
            self.bar.pushWarning("", "Geometriya topilmadi.")
            return
        self._put_computed(res, "hisoblandi")

    def _put_computed(self, res, verb):
        """res: {fid: {field: value}}. Bitta obyekt - vidjetga, ko'p - per-obyekt buferga."""
        if len(self.scope_ids) == 1 and list(res) == self.scope_ids:
            for k, v in res[self.scope_ids[0]].items():
                if k in self.editors:
                    self.editors[k].set_value(v, dirty=True)
        else:
            touched = set()
            for fid, vals in res.items():
                self.computed.setdefault(fid, {}).update(vals)
                touched.update(vals)
            for k in touched:
                if k in self.editors:
                    n = sum(1 for v in self.computed.values() if k in v)
                    self.editors[k].set_computed(f"{n} ta obyekt uchun {verb}")
        self._filter_fields(self.search.text())
        self._update_footer()
        if self.act_auto.isChecked():
            self._auto_timer.start()

    # ============================================================ id generator
    def _generate_id(self):
        layer = self.layer
        gen = self.profile.get("id_generator") or {}
        field, pattern = gen.get("field"), gen.get("pattern", "")
        if layer is None or not self.scope_ids or not field or "{seq" not in pattern:
            return
        m = re.fullmatch(r"(.*?)({seq(?::[^{}]*)?})(.*)", pattern)
        try:
            if m is None:
                raise ValueError(pattern)
            head_tpl, seq_tpl, tail_tpl = m.groups()
            seq_tpl.format(seq=1)
            placeholders = set(re.findall(r"{(\w+)", head_tpl + tail_tpl))
            (head_tpl + tail_tpl).format(**dict.fromkeys(placeholders, ""))
        except (ValueError, KeyError, IndexError):
            self.bar.pushWarning("", f"Identifikator shabloni noto'g'ri: {pattern}")
            return

        def vals_for(fid):
            f = self.features[fid]
            out = {}
            for p in placeholders:
                ed = self.editors.get(p)
                v = None
                if ed is not None and ed.is_dirty():
                    try:
                        v = ed.current()
                    except ValueError:
                        v = None
                elif layer.fields().indexOf(p) >= 0:
                    v = f[p]
                out[p] = norm_code(v) if v is not None else ""
            return out

        targets = list(self.scope_ids)
        if len(targets) > 1:
            empty = [fid for fid in targets if is_null(self.features[fid][field]) or
                     not str(self.features[fid][field]).strip()]
            if empty:
                targets = empty
            else:
                r = QMessageBox.question(self, "Atribut Paneli",
                                         f"Barcha {len(targets)} ta obyektda “{field}” bor. Hammasiga yangisi yaratilsinmi?",
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if r != QMessageBox.Yes:
                    return

        idx = layer.fields().indexOf(field)
        existing = [str(v) for v in layer.uniqueValues(idx) if not is_null(v)]
        counters, res, skipped = {}, {}, 0
        for fid in targets:
            pv = vals_for(fid)
            if any(not pv[p] for p in placeholders):
                skipped += 1
                continue
            key = (head_tpl.format(**pv), tail_tpl.format(**pv))
            if key not in counters:
                rx = re.compile(re.escape(key[0]) + r"([0-9]+)" + re.escape(key[1]))
                nums = [int(m.group(1)) for s in existing for m in [rx.match(s)] if m]
                counters[key] = max(nums, default=0)
            counters[key] += 1
            text = key[0] + seq_tpl.format(seq=counters[key]) + key[1]
            try:
                res[fid] = {field: text_to_value(layer.fields().at(idx), text)}
            except ValueError:
                self.bar.pushWarning("", f"“{text}” qiymati “{field}” maydoni turiga mos emas.")
                return
        if skipped:
            self.bar.pushWarning("", f"{skipped} ta obyekt o'tkazib yuborildi: "
                                  f"{', '.join(sorted(placeholders))} bo'sh.")
        if res:
            self._put_computed(res, "yaratildi")

    # ============================================================ misc
    def _show_help(self):
        QMessageBox.information(self, "Atribut Paneli - yorliqlar", (
            "Ctrl+Enter - qo'llash\n"
            "Esc - o'zgarishlarni bekor qilish\n"
            "Alt+← / Alt+→ - oldingi / keyingi obyekt\n"
            "Ctrl+Shift+C / Ctrl+Shift+V - atributlarni nusxalash / qo'yish\n"
            "Ctrl+1 ... Ctrl+9 - shablonni qo'llash\n"
            "Ctrl+F - maydon qidirish\n\n"
            "Bir nechta obyekt tanlansa, faqat o'zgartirilgan maydonlar hammasiga yoziladi; "
            "“Turli qiymatlar” - tanlangan obyektlarda bu maydon har xil degani.\n"
            "Har bir “Qo'llash” - bitta Undo (Ctrl+Z) qadami."))

    def closeEvent(self, e):
        self._maybe_save()
        super().closeEvent(e)

    def cleanup(self):
        self._auto_apply_pending()
        self._refresh_timer.stop()
        try:
            self.iface.currentLayerChanged.disconnect(self.set_layer)
        except (TypeError, RuntimeError):
            pass
        if self.layer is not None:
            self._connect_layer(self.layer, False)
        self.layer = None
