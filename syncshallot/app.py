"""Native twin-pane Qt interface. All filesystem work runs off the GUI thread."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import datetime
from html import escape
import json
from pathlib import Path
import sys
import threading
import time

from PySide6.QtCore import (QAbstractTableModel, QEvent, QModelIndex, QSettings,
                            QSortFilterProxyModel, Qt, QThread, QTimer, QUrl, Signal)
from PySide6.QtGui import QAction, QActionGroup, QColor, QDesktopServices, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QTableView,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import __version__, engine
from .progress import Estimator, planned_bytes
from .i18n import LANGUAGES, Translator

ICON = Path(__file__).parent / "assets" / "syncshallot.png"
MODES = ("left_to_right", "right_to_left", "two_way")
DEFAULT_RECOVERY = Path.home() / ".local/share/SyncShallot/recovery"


def allowed_actions(plan, row, recovery=True):
    actions = ["skip"]
    if row.status == "same" or row.status in engine.BLOCKED:
        return actions
    if row.status != "leftover":
        if row.left and plan.mode != "right_to_left":
            actions.append("copy_right")
        if row.right and plan.mode != "left_to_right":
            actions.append("copy_left")
    if engine.is_extra(plan, row):
        actions.extend(("isolate", "delete") if recovery else ("delete",))
    return actions


def plain_tooltip(text):
    """Qt guesses whether a tooltip is HTML. Names from a scanned drive must never be parsed as such."""
    return f'<p style="white-space:pre">{escape(text)}</p>'


def readable_size(entry, tr):
    if entry is None or entry.kind == "unreadable":
        return "—"
    if entry.kind == "dir":
        return tr("folder")
    return readable_bytes(entry.size)


def readable_duration(seconds, tr):
    minutes = round(seconds / 60)
    if minutes < 1:
        return tr("duration_short")
    if minutes < 60:
        return tr("duration_m", m=minutes)
    return tr("duration_hm", h=minutes // 60, m=minutes % 60)


def readable_bytes(value):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:,.0f} {unit}" if unit == "B" else f"{value:,.2f} {unit}"
        value /= 1024


class PlanModel(QAbstractTableModel):
    def __init__(self, tr, parent=None):
        super().__init__(parent)
        self.tr = tr
        self.plan = None

    def set_plan(self, plan):
        self.beginResetModel()
        self.plan = plan
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() or not self.plan else len(self.plan.rows)

    def columnCount(self, parent=QModelIndex()):
        return 8

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.tr(("path", "size", "date", "path", "size", "date", "status", "action")[section])

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not self.plan:
            return None
        row = self.plan.rows[index.row()]
        col = index.column()
        entry = row.left if col < 3 else row.right
        if role == Qt.ItemDataRole.DisplayRole:
            if col in (0, 3):
                return row.path + ("/" if entry and entry.kind == "dir" else "") if entry else "—"
            if col in (1, 4):
                return readable_size(entry, self.tr)
            if col in (2, 5):
                return datetime.fromtimestamp(entry.sig[4] / 1e9).strftime("%Y-%m-%d %H:%M:%S") if entry and entry.kind != "unreadable" else "—"
            if col == 6:
                return self.tr(row.status)
            return self.tr(row.action)
        if role == Qt.ItemDataRole.ToolTipRole:
            return plain_tooltip(row.path + "\n" + self.tr(row.status) + "\n" + self.tr(row.action))
        if role == Qt.ItemDataRole.ForegroundRole:
            palette = QApplication.palette()
            if col == 7 and row.action == "delete":
                return QColor("#d75261") if palette.window().color().lightness() < 128 else QColor("#a8162e")
            if (col < 3 and row.left is None) or (3 <= col < 6 and row.right is None) or row.status == "same":
                text, base = palette.text().color(), palette.base().color()
                return QColor.fromRgbF(*(a * .72 + b * .28 for a, b in zip(text.getRgbF()[:3], base.getRgbF()[:3])))
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (1, 4):
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


class PlanFilter(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.query = ""
        self.category = "all"

    def filterAcceptsRow(self, source_row, source_parent):
        plan = self.sourceModel().plan
        if not plan:
            return False
        row = plan.rows[source_row]
        if self.query not in row.path.casefold():
            return False
        return (self.category == "all" or
                (self.category == "changes" and row.status != "same") or
                (self.category == "extras" and engine.is_extra(plan, row)) or
                (self.category == "conflicts" and (row.status in engine.BLOCKED or
                    (plan.mode == "two_way" and row.status == "different" and row.action == "skip"))))


class Worker(QThread):
    result = Signal(object)
    failed = Signal(object)
    progress = Signal(object)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function
        self.cancel = threading.Event()
        self.last_progress = 0

    def report(self, *args):
        now = time.monotonic()
        completed, total, detail = args if len(args) == 3 else (None, None, args[0])
        if now - self.last_progress > .15 or (total and completed == total):
            self.last_progress = now
            self.progress.emit((completed, total, detail))

    def run(self):
        try:
            self.result.emit(self.function(self.cancel, self.report))
        except Exception as error:
            self.failed.emit(error)


class Review(QDialog):
    def __init__(self, plan, recovery, tr, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("review_title"))
        self.resize(1000, 650)
        layout = QVBoxLayout(self)
        selected = [r for r in plan.rows if r.action != "skip"]
        info = QLabel(tr(plan.mode) + "\n" + str(plan.left) + "\n" + str(plan.right))
        info.setTextFormat(Qt.TextFormat.PlainText)
        info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(info)
        help_label = QLabel(tr("review_help" if recovery is not None else "review_help_no_recovery"))
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        counts = Counter()
        for row in selected:
            if row.action.startswith("copy_"):
                source = row.left if row.action == "copy_right" else row.right
                dest = row.right if row.action == "copy_right" else row.left
                key = "new_dirs" if source.kind == "dir" else "overwrite" if dest else "new_files"
            else:
                key = row.action
            counts[key] += 1
        counter = QLabel(" · ".join(f"{tr(k)}: {v}" for k, v in counts.items()))
        counter.setWordWrap(True)
        layout.addWidget(counter)
        table = QTableWidget(len(selected), 3)
        table.setHorizontalHeaderLabels([tr("path"), tr("action"), tr("overwrite" if recovery is not None else "overwrite_no_recovery")])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        for i, row in enumerate(selected):
            dest = row.right if row.action == "copy_right" else row.left
            overwrite = bool(row.action.startswith("copy_") and dest and dest.kind == "file")
            for j, text in enumerate((row.path, tr(row.action), "✓" if overwrite else "—")):
                table.setItem(i, j, QTableWidgetItem(text))
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.setColumnWidth(0, 550)
        table.resizeColumnToContents(1)
        table.resizeColumnToContents(2)
        layout.addWidget(table)
        recovery_label = QLabel(tr("recovery") + ": " + (recovery if recovery is not None else tr("recovery_disabled")))
        recovery_label.setTextFormat(Qt.TextFormat.PlainText)
        recovery_label.setWordWrap(True)
        layout.addWidget(recovery_label)
        unresolved = sum(r.status in engine.BLOCKED or
                         (plan.mode == "two_way" and r.status == "different" and r.action == "skip") for r in plan.rows)
        if unresolved:
            label = QLabel(tr("unresolved", count=unresolved))
            label.setWordWrap(True)
            layout.addWidget(label)
        self.ack = QCheckBox(tr("acknowledge"))
        layout.addWidget(self.ack)
        self.deletion = QLineEdit()
        if counts["delete"]:
            warning = QLabel(tr("delete_warning", count=counts["delete"]))
            warning.setWordWrap(True)
            layout.addWidget(warning)
            self.deletion.setPlaceholderText("DELETE")
            layout.addWidget(self.deletion)
        else:
            self.deletion.hide()
        buttons = QDialogButtonBox()
        self.run_button = buttons.addButton(tr("execute"), QDialogButtonBox.ButtonRole.AcceptRole)
        cancel_button = buttons.addButton(tr("cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        cancel_button.setDefault(True)
        self.run_button.setAutoDefault(False)
        self.run_button.setEnabled(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        def enable():
            self.run_button.setEnabled(self.ack.isChecked() and (not counts["delete"] or self.deletion.text() == "DELETE"))
        self.ack.toggled.connect(enable)
        self.deletion.textChanged.connect(enable)

    def deletion_confirmed(self):
        return self.deletion.text() == "DELETE"


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or QSettings("SyncShallot", "SyncShallot")
        self.tr = Translator(self.settings.value("language", "nl"))
        self.plan = None
        self.worker = None
        self.pending_rescan = False
        self._columns_initialized = False
        self.last_recovery = ""
        self.estimator = Estimator()
        self.manual_window = None
        self.setWindowTitle("SyncShallot")
        self.setWindowIcon(QIcon(str(ICON)))
        self.resize(1440, 900)
        self.model = PlanModel(self.tr, self)
        self.proxy = PlanFilter(self)
        self.proxy.setSourceModel(self.model)
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        header = QHBoxLayout()
        mascot = QLabel()
        mascot.setPixmap(QPixmap(str(ICON)).scaled(66, 66, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        header.addWidget(mascot)
        brand = QLabel("<b style='font-size:22px'>SyncShallot</b><br>" + self.tr("tagline"))
        header.addWidget(brand, 1)
        self.duplicates_button = QPushButton(self.tr('dup_open'))
        self.duplicates_button.clicked.connect(self.open_duplicates)
        header.addWidget(self.duplicates_button)
        # Same inner line as the controls inside the frames below.
        header.setContentsMargins(10, 0, 10, 0)
        outer.addLayout(header)

        # Four framed boxes in two equal columns: the folders on top, direction and
        # comparison below. Titles sit in the frame; columns match the panes below.
        self.config = QWidget()
        options = QGridLayout(self.config)
        options.setContentsMargins(0, 0, 0, 0)
        # 3 px between the columns, the width of the splitter handle between the panes.
        options.setHorizontalSpacing(3)
        options.setVerticalSpacing(2)
        self.left = QLineEdit(str(self.settings.value("left", "")))
        self.right = QLineEdit(str(self.settings.value("right", "")))
        self.path_groups = []
        self.browse_buttons = []
        for side, (name, field) in enumerate((("left", self.left), ("right", self.right))):
            group = QGroupBox(self.tr(name))
            self.path_groups.append(group)
            box = QHBoxLayout(group)
            box.addWidget(field, 1)
            button = QPushButton(self.tr("browse"))
            button.clicked.connect(lambda checked=False, field=field: self.browse(field))
            self.browse_buttons.append(button)
            box.addWidget(button)
            options.addWidget(group, 0, side)
        self.mode = QComboBox()
        for key in MODES:
            self.mode.addItem(self.tr(key), key)
        # Left-side write protection is reset every launch and never loaded from profiles.
        self.mode.model().item(1).setEnabled(False)
        self.mode.model().item(2).setEnabled(False)
        self.method = QComboBox()
        self.method.addItem(self.tr("thorough"), True)
        self.method.addItem(self.tr("quick"), False)
        self.method.setCurrentIndex(int(self.settings.value("quick", 0)))
        self.choice_groups = []
        for side, (key, combo) in enumerate((("direction", self.mode), ("scan_method", self.method))):
            group = QGroupBox(self.tr(key))
            self.choice_groups.append(group)
            QHBoxLayout(group).addWidget(combo)
            options.addWidget(group, 1, side)
        options.setColumnStretch(0, 1)
        options.setColumnStretch(1, 1)
        outer.addWidget(self.config)

        self.options_dialog = QDialog(self)
        self.options_dialog.setWindowTitle(self.tr("preferences"))
        self.options_dialog.resize(820, 620)
        preferences = QVBoxLayout(self.options_dialog)
        self.unlock = QCheckBox(self.tr("unlock"))
        preferences.addWidget(self.unlock)
        self.direction_note = QLabel()
        self.direction_note.setWordWrap(True)
        self.direction_note.setFrameStyle(QFrame.Shape.StyledPanel)
        self.direction_note.setMargin(8)
        preferences.addWidget(self.direction_note)
        self.scan_note = QLabel(self.tr("scan_help"))
        self.scan_note.setWordWrap(True)
        preferences.addWidget(self.scan_note)
        self.advanced = QGroupBox(self.tr("advanced"))
        adv_layout = QVBoxLayout(self.advanced)
        self.advanced_body = QWidget()
        form = QFormLayout(self.advanced_body)
        self.recovery_enabled = QCheckBox(self.tr("recovery_enabled"))
        self.recovery_enabled.setChecked(str(self.settings.value("recovery_enabled", "true")).lower() not in ("false", "0"))
        form.addRow(self.recovery_enabled)
        self.recovery = QLineEdit(str(self.settings.value("recovery", str(DEFAULT_RECOVERY))))
        self.recovery.setPlaceholderText(str(DEFAULT_RECOVERY))
        recovery_row = QWidget()
        line = QHBoxLayout(recovery_row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.recovery)
        self.recovery_browse = QPushButton(self.tr("browse"))
        self.recovery_browse.clicked.connect(lambda: self.browse(self.recovery))
        line.addWidget(self.recovery_browse)
        form.addRow(self.tr("recovery"), recovery_row)
        self.recovery_help = QLabel(self.tr("recovery_help"))
        self.recovery_help.setWordWrap(True)
        form.addRow(self.recovery_help)
        self.excludes = QPlainTextEdit(str(self.settings.value("excludes", "")))
        self.excludes.setMaximumHeight(65)
        form.addRow(self.tr("excludes"), self.excludes)
        exclude_help = QLabel(self.tr("exclude_help"))
        exclude_help.setWordWrap(True)
        form.addRow(exclude_help)
        adv_layout.addWidget(self.advanced_body)
        preferences.addWidget(self.advanced)
        preferences.addStretch(1)
        options_buttons = QDialogButtonBox()
        options_buttons.addButton(self.tr("close"), QDialogButtonBox.ButtonRole.RejectRole)
        options_buttons.rejected.connect(self.options_dialog.reject)
        preferences.addWidget(options_buttons)

        self.action_bar = QGroupBox(self.tr("results"))
        actions = QHBoxLayout(self.action_bar)
        self.compare_button = QPushButton(self.tr("compare"))
        self.compare_button.setProperty("primary", True)
        self.review_button = QPushButton(self.tr("review"))
        self.review_button.setEnabled(False)
        self.compare_button.clicked.connect(self.start_compare)
        self.review_button.clicked.connect(self.review)
        actions.addWidget(self.compare_button)
        actions.addWidget(self.review_button)
        self.search = QLineEdit()
        self.search.setPlaceholderText(self.tr("search"))
        self.search.textChanged.connect(self.filter_rows)
        actions.addWidget(self.search, 1)
        self.filter = QComboBox()
        for category in ("all", "changes", "extras", "conflicts"):
            self.filter.addItem(self.tr(category), category)
        self.filter.currentIndexChanged.connect(self.filter_rows)
        actions.addWidget(self.filter)
        outer.addWidget(self.action_bar)
        self.summary = QLabel(self.tr("empty"))
        summary_font = self.summary.font()
        summary_font.setPointSizeF(summary_font.pointSizeF() + 2)
        summary_font.setBold(True)
        self.summary.setFont(summary_font)
        self.summary.setWordWrap(True)
        outer.addWidget(self.summary)

        self.splitter = QSplitter()
        self.views = []
        for side in range(2):
            view = QTableView()
            view.setModel(self.proxy)
            view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            view.setAlternatingRowColors(True)
            view.setWordWrap(False)
            # Shown only when the columns do not fit; see sync_horizontal_scrollbars.
            view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            view.verticalHeader().setDefaultSectionSize(27)
            view.verticalHeader().hide()
            view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            visible = (0, 1, 2, 6) if side == 0 else (3, 4, 5, 7)
            for col in range(8):
                view.setColumnHidden(col, col not in visible)
            view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            view.horizontalHeader().setMinimumSectionSize(48)
            view.setColumnWidth(visible[0], 320)
            for col in visible[1:]:
                view.setColumnWidth(col, 105 if col in (1, 4) else 150 if col in (2, 5) else 190)
            self.splitter.addWidget(view)
            self.views.append(view)
        self.views[1].setSelectionModel(self.views[0].selectionModel())
        self.views[0].verticalScrollBar().valueChanged.connect(self.views[1].verticalScrollBar().setValue)
        self.views[1].verticalScrollBar().valueChanged.connect(self.views[0].verticalScrollBar().setValue)
        outer.addWidget(self.splitter, 1)
        self.scrollbar_timer = QTimer(self)
        self.scrollbar_timer.setSingleShot(True)
        self.scrollbar_timer.timeout.connect(self.sync_horizontal_scrollbars)
        for view in self.views:
            view.installEventFilter(self)
            view.horizontalHeader().sectionResized.connect(self.scrollbar_timer.start)
            view.horizontalHeader().geometriesChanged.connect(self.scrollbar_timer.start)
        self.splitter.splitterMoved.connect(self.scrollbar_timer.start)
        # Bottom row in the same two columns as the boxes above and the panes:
        # row actions on the left, progress with Stop on the right.
        self.batch_bar = QGroupBox(self.tr("selected"))
        batch = QHBoxLayout(self.batch_bar)
        self.batch_action = QComboBox()
        for key in ("skip", "copy_right", "copy_left", "isolate", "delete"):
            self.batch_action.addItem(self.tr(key), key)
        batch.addWidget(self.batch_action, 1)
        self.batch_apply = QPushButton(self.tr("apply"))
        self.batch_apply.clicked.connect(self.apply_actions)
        batch.addWidget(self.batch_apply)
        self.progress_group = QGroupBox(self.tr("progress"))
        box = QHBoxLayout(self.progress_group)
        bars = QVBoxLayout()
        bars.setSpacing(3)
        # Current file on top, the overall total underneath. Both stay in place when idle,
        # so nothing shifts when a task starts.
        self.file_progress = QProgressBar()
        self.progress = QProgressBar()
        bars.addWidget(self.file_progress)
        bars.addWidget(self.progress)
        box.addLayout(bars, 1)
        self.stop_button = QPushButton(self.tr("stop"))
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop)
        box.addWidget(self.stop_button)
        bottom = QGridLayout()
        bottom.setHorizontalSpacing(3)
        bottom.addWidget(self.batch_bar, 0, 0)
        bottom.addWidget(self.progress_group, 0, 1)
        bottom.setColumnStretch(0, 1)
        bottom.setColumnStretch(1, 1)
        outer.addLayout(bottom)
        # Buttons and labels at the end of each row form one equally wide column.
        side = [*self.browse_buttons, self.batch_apply, self.stop_button]
        width = max(widget.sizeHint().width() for widget in side)
        for widget in side:
            widget.setFixedWidth(width)
        # The filter and the duplicates button form one column on the inner line.
        wide = max(self.filter.sizeHint().width(), self.duplicates_button.sizeHint().width())
        self.filter.setFixedWidth(wide)
        self.duplicates_button.setFixedWidth(wide)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(250)
        self.log.setMaximumHeight(85)
        self.log.hide()
        outer.addWidget(self.log)
        file_menu = self.menuBar().addMenu(self.tr("file"))
        self.file_actions = []
        self.duplicates_action = file_menu.addAction(self.tr('dup_open'))
        self.duplicates_action.triggered.connect(self.open_duplicates)
        self.file_actions.append(self.duplicates_action)
        file_menu.addSeparator()
        for key, callback in (("save_profile", self.save_profile), ("load_profile", self.load_profile), ("export", self.export), ("open_recovery", self.open_recovery)):
            action = QAction(self.tr(key), self)
            action.triggered.connect(callback)
            file_menu.addAction(action)
            self.file_actions.append(action)
        self.options_menu = self.menuBar().addMenu(self.tr("options"))
        self.settings_action = self.options_menu.addAction(self.tr("preferences"))
        self.settings_action.triggered.connect(self.open_options)
        self.language_menu = self.options_menu.addMenu(self.tr("language"))
        self.language_group = QActionGroup(self)
        self.language_group.setExclusive(True)
        self.language_actions = {}
        for code, name in LANGUAGES.items():
            action = QAction(name, self)
            action.setCheckable(True)
            action.setData(code)
            action.setChecked(code == self.tr.language)
            self.language_group.addAction(action)
            self.language_menu.addAction(action)
            self.language_actions[code] = action
        self.language_group.triggered.connect(lambda action: self.change_language(action.data()))
        help_menu = self.menuBar().addMenu(self.tr("help"))
        self.manual_action = help_menu.addAction(self.tr("manual"))
        self.manual_action.setShortcut(QKeySequence("F1"))
        self.manual_action.triggered.connect(self.manual)
        self.about_action = help_menu.addAction(self.tr("about"))
        self.about_action.triggered.connect(self.about)
        for field in (self.left, self.right):
            field.textChanged.connect(self.invalidate)
        self.excludes.textChanged.connect(self.invalidate)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.method.currentIndexChanged.connect(self.invalidate)
        self.unlock.toggled.connect(self.unlock_changed)
        self.recovery_enabled.toggled.connect(self.recovery_toggled)
        self.recovery_toggled(self.recovery_enabled.isChecked())
        self.mode_changed()
        self.set_busy(False)
        # Start on the primary action instead of the first button in the window.
        self.compare_button.setFocus()
        self.statusBar().showMessage(self.tr("ready"))

    def browse(self, field):
        path = QFileDialog.getExistingDirectory(self, self.tr("browse"), field.text() or str(Path.home()))
        if path:
            field.setText(path)

    def open_duplicates(self):
        if self.worker is not None:
            return
        from .duplicates_ui import DuplicateDialog
        dialog = DuplicateDialog(self, self.tr, self.settings)
        dialog.changed.connect(self.duplicates_changed)
        dialog.exec()
        dialog.deleteLater()

    def duplicates_changed(self, root):
        if self.plan is None:
            return
        root = Path(root)
        if any(root == path or root in path.parents or path in root.parents for path in (self.plan.left, self.plan.right)):
            self.invalidate()

    def open_options(self, focus_recovery=False):
        if focus_recovery:
            def focus():
                self.recovery.setFocus()
                self.recovery.selectAll()
            QTimer.singleShot(0, focus)
        self.options_dialog.exec()
        self.save_settings()

    def invalidate(self, *_):
        if self.plan:
            self.plan = None
            self.model.set_plan(None)
            self.summary.setText(self.tr("stale"))
        self.review_button.setEnabled(False)

    def recovery_folder(self):
        """The folder for engine.execute, or None when recovery copies are switched off."""
        return self.recovery.text().strip() if self.recovery_enabled.isChecked() else None

    def recovery_toggled(self, enabled):
        self.recovery.setEnabled(enabled)
        self.recovery_browse.setEnabled(enabled)
        self.recovery_help.setText(self.tr("recovery_help" if enabled else "recovery_off_help"))
        self.batch_action.model().item(self.batch_action.findData("isolate")).setEnabled(enabled)
        if not enabled and self.batch_action.currentData() == "isolate":
            self.batch_action.setCurrentIndex(0)
        if not enabled and self.plan:
            changed = False
            for row in self.plan.rows:
                if row.action == "isolate":
                    row.action = "skip"
                    changed = True
            if changed and self.plan.rows:
                self.model.dataChanged.emit(self.model.index(0, 0), self.model.index(len(self.plan.rows) - 1, 7))
                self.filter_rows()
                self.update_summary()

    def unlock_changed(self, enabled):
        self.mode.model().item(1).setEnabled(enabled)
        self.mode.model().item(2).setEnabled(enabled)
        if not enabled:
            self.mode.setCurrentIndex(0)
        self.invalidate()

    def mode_changed(self, *_):
        key = {"left_to_right": "protected_left", "right_to_left": "protected_right", "two_way": "two_way_warning"}[self.mode.currentData()]
        self.direction_note.setText(self.tr(key))
        mode = self.mode.currentData()
        for side, group in enumerate(self.path_groups):
            role = "both_role" if mode == "two_way" else "protected_role" if (side == 0) == (mode == "left_to_right") else "target_role"
            group.setTitle(self.tr("left" if side == 0 else "right") + " · " + self.tr(role))
        self.invalidate()

    def filter_rows(self, *_):
        modern = hasattr(self.proxy, "endFilterChange")
        if modern:
            self.proxy.beginFilterChange()
        self.proxy.query = self.search.text().casefold()
        self.proxy.category = self.filter.currentData()
        if modern:
            self.proxy.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        else:
            self.proxy.invalidateFilter()

    def update_summary(self):
        if not self.plan:
            return
        counts = Counter(r.status for r in self.plan.rows)
        self.summary.setText(self.tr("summary", total=len(self.plan.rows), same=counts["same"], different=counts["different"],
            extras=sum(engine.is_extra(self.plan, r) for r in self.plan.rows),
            conflicts=sum(r.status in engine.BLOCKED or (self.plan.mode == "two_way" and r.status == "different" and r.action == "skip") for r in self.plan.rows),
            actions=sum(r.action != "skip" for r in self.plan.rows)))

    def apply_actions(self):
        if not self.plan:
            return
        action = self.batch_action.currentData()
        indices = self.views[0].selectionModel().selectedRows()
        selected = {self.proxy.mapToSource(index).row() for index in indices}
        paths = {self.plan.rows[i].path for i in selected}
        # Folder operations include descendants so isolation preserves whole trees.
        rows = [r for r in self.plan.rows if r.path in paths or any(p.as_posix() in paths for p in Path(r.path).parents)]
        lookup = {r.path: r for r in self.plan.rows}
        for row in rows:
            if action in allowed_actions(self.plan, row, self.recovery_enabled.isChecked()):
                row.action = action
                if action.startswith("copy_"):
                    # Include missing ancestors if the user previously disabled them.
                    for ancestor in Path(row.path).parents:
                        parent = lookup.get(ancestor.as_posix())
                        if parent and action in allowed_actions(self.plan, parent):
                            parent.action = action
        if self.plan.rows:
            self.model.dataChanged.emit(self.model.index(0, 0), self.model.index(len(self.plan.rows)-1, 7))
        self.filter_rows()
        self.update_summary()

    def set_busy(self, busy):
        self.duplicates_button.setEnabled(not busy)
        for widget in (self.config, self.action_bar, self.batch_bar):
            widget.setEnabled(not busy)
        self.options_menu.setEnabled(not busy)
        for action in self.file_actions:
            action.setEnabled(not busy)
        self.stop_button.setEnabled(busy)
        if busy:
            # Unknown total: plain text instead of an invented percentage. A busy indicator
            # draws no text, so activity shows on the file bar until bytes are reported.
            self.reset_bar(self.progress, self.tr("progress_total") + " · " + self.tr("scan_progress"))
            self.file_progress.setRange(0, 0)
        else:
            self.reset_bar(self.file_progress, self.tr("progress_file") + " · " + self.tr("progress_idle"))
            self.reset_bar(self.progress, self.tr("progress_total") + " · " + self.tr("progress_idle"))
        self.review_button.setEnabled(not busy and self.plan is not None)

    @staticmethod
    def reset_bar(bar, text):
        bar.setRange(0, 1)
        bar.setValue(0)
        bar.setFormat(text)

    def launch(self, function, callback, execution_total=None):
        self.set_busy(True)
        if execution_total is not None:
            self.show_progress((0, execution_total, engine.FileProgress("check", "")))
        self.worker = Worker(function, self)
        self.worker.result.connect(callback)
        self.worker.failed.connect(self.failed)
        self.worker.progress.connect(self.show_progress)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def show_progress(self, update):
        completed, total, detail = update
        if isinstance(detail, engine.FileProgress):
            self.estimator.update(detail.phase, detail.path, detail.processed, detail.total)
        if total is not None and total > 0:
            text = self.tr("progress_total") + " · " + self.tr("action_progress", completed=completed, total=total) + " · %p%"
            fraction = self.estimator.fraction()
            if fraction is not None:
                # Bytes, not action count, so the percentage matches the remaining time.
                self.progress.setRange(0, 1000)
                self.progress.setValue(int(fraction * 1000))
                remaining = self.estimator.remaining()
                if remaining is not None and completed < total:
                    text += " · " + self.tr("eta", time=readable_duration(remaining, self.tr))
            else:
                self.progress.setRange(0, total)
                self.progress.setValue(completed)
            self.progress.setFormat(text)
        if isinstance(detail, engine.FileProgress):
            phase = self.tr("phase_" + detail.phase)
            message = phase + (" · " + detail.path if detail.path else "")
            if detail.total > 0:
                self.file_progress.setRange(0, 1000)
                self.file_progress.setValue(min(1000, detail.processed * 1000 // detail.total))
                text = self.tr("progress_file") + " · " + phase + " · " + self.tr("byte_progress",
                    done=f"{detail.processed / (1024 * 1024):.1f}", total=f"{detail.total / (1024 * 1024):.1f}") + " · %p%"
                speed = self.estimator.speed()
                if speed is not None:
                    text += " · " + self.tr("speed", speed=readable_bytes(speed))
                self.file_progress.setFormat(text)
            else:
                self.file_progress.setRange(0, 0)
            self.statusBar().showMessage(message)
        else:
            self.file_progress.setRange(0, 0)
            self.statusBar().showMessage(str(detail))

    def start_compare(self):
        if self.worker and self.worker.isRunning():
            return
        left, right = self.left.text().strip(), self.right.text().strip()
        if not left or not right:
            QMessageBox.information(self, "SyncShallot", self.tr("empty"))
            return
        mode, thorough = self.mode.currentData(), self.method.currentData()
        if mode != "left_to_right" and not self.unlock.isChecked():
            return
        excludes = tuple(p.strip() for p in self.excludes.toPlainText().splitlines() if p.strip())
        self.invalidate()
        self.summary.setText(self.tr("scanning"))
        self.statusBar().showMessage(self.tr("scanning"))
        self.save_settings()
        self.estimator = Estimator()
        self.launch(lambda cancel, progress: engine.compare(left, right, mode, thorough, excludes, cancel, progress), self.compared)

    def compared(self, plan):
        self.plan = plan
        self.model.set_plan(plan)
        self.update_summary()
        self.statusBar().showMessage(self.tr("ready"))

    def review(self):
        if not self.plan:
            return
        if not any(r.action != "skip" for r in self.plan.rows):
            QMessageBox.information(self, "SyncShallot", self.tr("no_actions"))
            return
        plan = self.plan
        recovery = self.recovery_folder()
        dialog = Review(plan, recovery, self.tr, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        # What was typed, not what the plan needs: the engine checks this independently.
        allow_delete = dialog.deletion_confirmed()
        if plan.mode != "left_to_right" and not self.unlock.isChecked():
            return
        self.summary.setText(self.tr("working"))
        self.save_settings()
        allow_left = self.unlock.isChecked()
        self.estimator = Estimator(planned_bytes(plan, recovery is not None))
        self.launch(lambda cancel, progress: engine.execute(plan, recovery, cancel, progress,
            allow_permanent_delete=allow_delete, allow_left_changes=allow_left),
            self.executed, sum(r.action != "skip" for r in plan.rows))

    def executed(self, result):
        self.log.show()
        if result["recovery"]:
            self.last_recovery = result["recovery"]
            self.log.appendPlainText(self.tr("done", count=result["completed"], path=result["recovery"]))
        else:
            self.log.appendPlainText(self.tr("done_no_recovery", count=result["completed"]))
        self.invalidate()
        self.pending_rescan = True

    def failed(self, error):
        recovery_problem = isinstance(error, engine.RecoveryFolderError)
        space_problem = isinstance(error, engine.RecoverySpaceError)
        message = str(error)
        if isinstance(error, engine.Cancelled) or isinstance(getattr(error, "__cause__", None), engine.Cancelled):
            message = self.tr("stopped_by_user") + message.removeprefix("cancelled")
        self.pending_rescan = False
        self.invalidate()
        title = self.tr("recovery_error") if recovery_problem else self.tr("recovery_space_error") if space_problem else self.tr("error")
        self.summary.setText(title)
        self.statusBar().showMessage(title)
        self.log.show()
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("SyncShallot")
        box.setText(title)
        change_folder = None
        if recovery_problem:
            information = self.tr("recovery_error_help", path=error.path or self.tr("recovery_not_set"))
            self.log.appendPlainText(title + "\n" + information)
            box.setInformativeText(information)
            box.setDetailedText(error.detail)
            change_folder = box.addButton(self.tr("recovery_change"), QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Ok)
        elif space_problem:
            information = self.tr("recovery_space_help", path=error.path,
                                  size=readable_bytes(error.required))
            self.log.appendPlainText(title + "\n" + information)
            box.setInformativeText(information)
            change_folder = box.addButton(self.tr("recovery_change"), QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Ok)
        else:
            self.log.appendPlainText(message)
            help_key = "error_help" if self.recovery_enabled.isChecked() else "error_help_no_recovery"
            box.setInformativeText(self.tr(help_key) + "\n\n" + message)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.exec()
        if change_folder is not None and box.clickedButton() is change_folder:
            QTimer.singleShot(0, lambda: self.open_options(focus_recovery=True))

    def finished(self):
        self.set_busy(False)
        self.worker.deleteLater()
        self.worker = None
        if self.pending_rescan:
            self.pending_rescan = False
            QTimer.singleShot(0, self.start_compare)

    def stop(self):
        if self.worker:
            self.worker.cancel.set()
            self.stop_button.setEnabled(False)

    def profile(self):
        return {"schema": 1, "left": self.left.text(), "right": self.right.text(),
                "mode": self.mode.currentData(), "thorough": self.method.currentData(),
                "excludes": self.excludes.toPlainText(), "recovery": self.recovery.text()}

    def save_settings(self):
        if self._columns_initialized:
            for side, view in enumerate(self.views):
                self.settings.setValue(f"columns/{side}", view.horizontalHeader().saveState())
        for key, value in self.profile().items():
            if key not in ("mode", "schema", "thorough"):
                self.settings.setValue(key, value)
        self.settings.setValue("quick", self.method.currentIndex())
        self.settings.setValue("recovery_enabled", self.recovery_enabled.isChecked())
        self.settings.setValue("language", self.tr.language)
        self.settings.sync()

    def save_profile(self):
        path, _ = QFileDialog.getSaveFileName(self, self.tr("save_profile"), "", "JSON (*.json)")
        if path:
            try:
                Path(path).write_text(json.dumps(self.profile(), indent=2, ensure_ascii=True), encoding="utf-8")
            except OSError as error:
                self.failed(str(error))

    def confirm_profile_recovery(self, path):
        """A profile from someone else could send recovery copies to an unexpected place."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("SyncShallot")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(self.tr("profile_recovery"))
        box.setInformativeText(self.tr("profile_recovery_help", new=path.strip() or self.tr("recovery_not_set"),
                                       old=self.recovery.text().strip() or self.tr("recovery_not_set")))
        use = box.addButton(self.tr("profile_recovery_use"), QMessageBox.ButtonRole.AcceptRole)
        keep = box.addButton(self.tr("profile_recovery_keep"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() is use

    def load_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, self.tr("load_profile"), "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if data.get("schema") != 1 or not all(isinstance(data.get(k), str) for k in ("left", "right", "recovery", "excludes")) or not isinstance(data.get("thorough"), bool):
                raise ValueError("Invalid SyncShallot profile")
            self.unlock.setChecked(False)
            self.mode.setCurrentIndex(0)
            self.left.setText(data["left"])
            self.right.setText(data["right"])
            if data["recovery"].strip() != self.recovery.text().strip() and self.confirm_profile_recovery(data["recovery"]):
                self.recovery.setText(data["recovery"])
            self.excludes.setPlainText(data["excludes"])
            self.method.setCurrentIndex(0 if data["thorough"] else 1)
            # Imported profiles never unlock source writes or restore destructive actions.
        except (ValueError, OSError, TypeError, AttributeError) as error:
            self.failed(str(error))

    def export(self):
        if not self.plan:
            return
        path, _ = QFileDialog.getSaveFileName(self, self.tr("export"), "", "JSON (*.json)")
        if path:
            try:
                data = {"left": str(self.plan.left), "right": str(self.plan.right), "mode": self.plan.mode,
                        "thorough": self.plan.thorough, "rows": [asdict(r) for r in self.plan.rows]}
                Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=True), encoding="utf-8")
            except OSError as error:
                self.failed(str(error))

    def open_recovery(self):
        path = self.last_recovery or self.recovery.text()
        if path and Path(path).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def manual(self):
        from .manual import ManualWindow
        if self.manual_window is None:
            self.manual_window = ManualWindow(self, self.tr)
        self.manual_window.show()
        self.manual_window.raise_()
        self.manual_window.activateWindow()

    def about(self):
        from .about import AboutDialog
        AboutDialog(self, self.tr).exec()

    def change_language(self, language):
        if language == self.tr.language:
            return
        self.save_settings()
        self.settings.setValue("language", language)
        new_window = MainWindow(self.settings)
        QApplication.instance().window = new_window
        new_window.show()
        self.close()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and watched in getattr(self, "views", ()):
            self.scrollbar_timer.start()
        return super().eventFilter(watched, event)

    def sync_horizontal_scrollbars(self):
        """Show the horizontal scroll bars only when a pane's columns do not fit, and then on
        both panes, so their viewports keep the same height and rows stay level."""
        needed = any(view.horizontalHeader().length() > view.viewport().width() for view in self.views)
        policy = Qt.ScrollBarPolicy.ScrollBarAlwaysOn if needed else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        for view in self.views:
            if view.horizontalScrollBarPolicy() != policy:
                view.setHorizontalScrollBarPolicy(policy)

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "SyncShallot", self.tr("busy_close"))
            event.ignore()
        else:
            if self.manual_window is not None:
                self.manual_window.close()
                self.manual_window.deleteLater()
                self.manual_window = None
            # Do not overwrite a just-selected language during window replacement.
            language = self.settings.value("language", self.tr.language)
            self.save_settings()
            self.settings.setValue("language", language)
            event.accept()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._columns_initialized:
            for side, view in enumerate(self.views):
                header = view.horizontalHeader()
                saved = self.settings.value(f"columns/{side}")
                if not saved or not header.restoreState(saved):
                    view.setColumnWidth(0 if side == 0 else 3,
                                        max(220, view.viewport().width() - 105 - 150 - 190 - 2))
                # A restored layout must never lock the path column again.
                header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
                # The last visible column fills the pane, so the grid reaches its right edge.
                # Set after restoreState, which would bring back an older saved value.
                header.setStretchLastSection(True)
            self._columns_initialized = True


def install_style(app):
    """Use the system palette for both light and dark desktops, with familiar compact controls."""
    app.setStyle("Fusion")
    app.setStyleSheet("""
        QPushButton { padding: 5px 10px; border-radius: 4px; min-height: 20px;
            border: 1px solid palette(mid); background: palette(button); color: palette(button-text); }
        QPushButton:hover:enabled { background: palette(midlight); border-color: palette(highlight); }
        QPushButton:pressed:enabled { background: palette(mid); }
        QPushButton:focus { border: 1px solid palette(highlight); }
        QPushButton:disabled { color: palette(disabled, button-text); border-color: palette(mid); }
        QToolButton { padding: 5px 10px; }
        QGroupBox { font-weight: 600; margin-top: 9px; padding-top: 9px; }
        QGroupBox::title { subcontrol-origin: margin; left: 8px; }
        QLineEdit, QComboBox { padding: 4px; min-height: 22px; }
        QTableView { gridline-color: palette(mid); }
        QHeaderView::section { padding: 5px; }
        QPushButton[primary="true"]:enabled { background: palette(highlight); color: palette(highlighted-text); }
        QSplitter::handle { background: palette(mid); width: 3px; }
    """)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SyncShallot")
    app.setOrganizationName("SyncShallot")
    app.setWindowIcon(QIcon(str(ICON)))
    install_style(app)
    if "--selftest" in sys.argv[1:]:
        from .selftest import run
        return run(app)
    window = MainWindow()
    app.window = window
    window.show()
    return app.exec()
