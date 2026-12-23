import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import time
from PySide6.QtCore import QSettings, Qt, QItemSelectionModel, QPoint, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QTableWidget
from PySide6.QtTest import QTest
from syncshallot.app import MainWindow, Review, Worker, allowed_actions, install_style
from syncshallot.i18n import LANGUAGES, TEXT, Translator
from syncshallot import engine


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        install_style(cls.app)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.settings = QSettings(str(self.base / "settings.ini"), QSettings.Format.IniFormat)
        self.window = MainWindow(self.settings)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temp.cleanup()

    def plan(self):
        a, b = self.base / "nas", self.base / "usb"
        a.mkdir()
        b.mkdir()
        (a / "film-4k").write_bytes(b"new")
        (b / "film-720p").write_bytes(b"old")
        return engine.compare(a, b)

    def test_all_languages_render_and_have_equal_format_fields(self):
        from string import Formatter
        for key, translations in TEXT.items():
            self.assertEqual(len(translations), 5, key)
            fields = [{f for _, f, _, _ in Formatter().parse(text) if f} for text in translations]
            self.assertTrue(all(f == fields[0] for f in fields), key)
        for lang in LANGUAGES:
            self.settings.setValue("language", lang)
            window = MainWindow(self.settings)
            window.show()
            self.app.processEvents()
            self.assertEqual(window.tr.language, lang)
            self.assertFalse(window.unlock.isChecked())
            window.close()
            window.deleteLater()

    def test_protection_defaults_and_unlock(self):
        self.assertFalse(self.window.mode.model().item(1).isEnabled())
        self.assertFalse(self.window.mode.model().item(2).isEnabled())
        self.window.unlock.setChecked(True)
        self.assertTrue(self.window.mode.model().item(2).isEnabled())
        self.window.mode.setCurrentIndex(2)
        self.window.unlock.setChecked(False)
        self.assertEqual(self.window.mode.currentData(), "left_to_right")

    def test_stable_window_has_no_preview_label_even_with_old_environment(self):
        with patch.dict(os.environ, {'SYNCSHALLOT_PREVIEW': '1'}):
            window = MainWindow(self.settings)
            self.assertEqual(window.windowTitle(), 'SyncShallot')
            window.close()
            window.deleteLater()
        self.app.processEvents()

    def test_dual_panes_filter_and_selection_are_linked(self):
        plan = self.plan()
        self.window.compared(plan)
        self.assertIs(self.window.views[0].selectionModel(), self.window.views[1].selectionModel())
        self.window.filter.setCurrentIndex(2)
        self.assertEqual(self.window.proxy.rowCount(), 1)
        self.window.views[0].selectionModel().select(self.window.proxy.index(0, 0), QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        self.window.batch_action.setCurrentIndex(3)
        self.window.apply_actions()
        self.assertEqual(next(r for r in plan.rows if r.path == "film-720p").action, "isolate")

    def test_review_cannot_execute_without_ack_or_delete_phrase(self):
        plan = self.plan()
        next(r for r in plan.rows if r.path == "film-720p").action = "delete"
        dialog = Review(plan, str(self.base / "history"), Translator("nl"))
        self.assertFalse(dialog.run_button.isEnabled())
        dialog.ack.setChecked(True)
        self.assertFalse(dialog.run_button.isEnabled())
        dialog.deletion.setText("DELETE")
        self.assertTrue(dialog.run_button.isEnabled())
        dialog.deletion.setText("")
        self.assertFalse(dialog.run_button.isEnabled())
        dialog.close()

    def test_settings_change_invalidates_old_plan(self):
        self.window.compared(self.plan())
        self.window.left.setText("/different/path")
        self.assertIsNone(self.window.plan)
        self.assertEqual(self.window.model.rowCount(), 0)
        self.assertFalse(self.window.review_button.isEnabled())

    def wait_worker(self):
        deadline = time.monotonic() + 20
        while self.window.worker is not None or self.window.pending_rescan:
            self.app.processEvents()
            # Let the Python worker run, then dispatch queued Qt signals and rescans.
            time.sleep(0.005)
            QTest.qWait(5)
            if time.monotonic() > deadline:
                self.fail("Worker did not finish")

    def test_full_async_compare_execute_and_rescan(self):
        plan = self.plan()
        self.window.left.setText(str(plan.left))
        self.window.right.setText(str(plan.right))
        self.window.recovery.setText(str(self.base / "history"))
        self.window.start_compare()
        self.wait_worker()
        self.assertIsNotNone(self.window.plan)
        next(r for r in self.window.plan.rows if r.path == "film-720p").action = "isolate"
        with patch.object(Review, "exec", return_value=Review.DialogCode.Accepted):
            self.window.review()
        self.wait_worker()
        self.assertIsNotNone(self.window.plan)
        self.assertTrue(all(r.status == "same" for r in self.window.plan.rows))
        self.assertFalse((plan.right / "film-720p").exists())
        self.assertTrue((plan.right / "film-4k").exists())

    def test_path_columns_can_be_dragged_even_while_busy(self):
        self.window.show()
        self.app.processEvents()
        self.window.set_busy(True)
        for side, column in ((0, 0), (1, 3)):
            view = self.window.views[side]
            header = view.horizontalHeader()
            old = header.sectionSize(column)
            boundary = header.sectionViewportPosition(column) + old - 1
            start = QPoint(boundary, header.height() // 2)
            end = start + QPoint(70, 0)
            QTest.mousePress(header.viewport(), Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(header.viewport(), end)
            QTest.mouseRelease(header.viewport(), Qt.MouseButton.LeftButton, pos=end)
            self.assertGreater(header.sectionSize(column), old + 40)

    def test_column_widths_survive_restart(self):
        self.window.show()
        self.app.processEvents()
        self.window.views[0].setColumnWidth(0, 473)
        self.window.views[1].setColumnWidth(3, 527)
        self.window.save_settings()
        restored = MainWindow(self.settings)
        restored.show()
        self.app.processEvents()
        self.assertEqual(restored.views[0].columnWidth(0), 473)
        self.assertEqual(restored.views[1].columnWidth(3), 527)
        restored.close()
        restored.deleteLater()

    def test_execution_progress_has_real_counts_and_large_file_percentage(self):
        self.window.set_busy(True)
        gigabyte = 1024 ** 3
        detail = engine.FileProgress("isolate", "large.mkv", 3 * gigabyte, 12 * gigabyte)
        self.window.show_progress((17, 40, detail))
        self.assertEqual(self.window.progress.maximum(), 40)
        self.assertEqual(self.window.progress.value(), 17)
        self.assertIn("17 van 40", self.window.progress.format())
        self.assertEqual(self.window.file_progress.value(), 250)
        self.window.show_progress((40, 40, "last.mkv"))
        self.assertEqual(self.window.progress.value(), 40)
        # Without byte progress the file bar stays in place and shows activity.
        self.assertEqual(self.window.file_progress.maximum(), 0)

    def test_scan_has_no_invented_overall_percentage(self):
        self.window.set_busy(True)
        self.window.show_progress((None, None, engine.FileProgress("scan", "file", 25, 100)))
        self.assertEqual(self.window.progress.value(), 0)
        self.assertEqual(self.window.progress.format(), "Totaal · Vergelijken · totaal nog onbekend")
        self.assertEqual(self.window.file_progress.value(), 250)

    def test_worker_preserves_numbers_and_always_reports_final_completion(self):
        worker = Worker(lambda *_: None)
        updates = []
        worker.progress.connect(updates.append)
        worker.last_progress = time.monotonic()
        worker.report(1355, 1355, "last")
        self.assertEqual(updates, [(1355, 1355, "last")])
        worker.deleteLater()

    def test_recovery_error_identifies_full_path_and_how_to_change_it(self):
        self.window.compared(self.plan())
        location = '/run/media/deck/old-drive/Geïsoleerd'
        error = engine.RecoveryFolderError(location, 'Permission denied')
        dialogs = []
        def capture(dialog):
            dialogs.append(dialog)
            return QMessageBox.StandardButton.Ok
        with patch.object(QMessageBox, 'exec', capture):
            self.window.failed(error)
        dialog = dialogs[0]
        self.assertEqual(dialog.text(), self.window.tr('recovery_error'))
        self.assertIn(location, dialog.informativeText())
        self.assertIn('Opties → Instellingen… → Herstel- en isolatiemap', dialog.informativeText())
        self.assertIn('nog geen bestandsacties', dialog.informativeText())
        self.assertNotIn('logboek staan', dialog.informativeText())
        self.assertTrue(any(button.text() == 'Herstelmap wijzigen…' for button in dialog.buttons()))
        self.assertIsNone(self.window.plan)

    def test_change_recovery_button_opens_settings_at_recovery_field(self):
        real_exec = QMessageBox.exec
        def click_change(dialog):
            button = next(b for b in dialog.buttons() if b.text() == self.window.tr('recovery_change'))
            timeout = QTimer(dialog)
            timeout.setSingleShot(True)
            timeout.timeout.connect(dialog.reject)
            timeout.start(1000)
            QTimer.singleShot(0, button.click)
            result = real_exec(dialog)
            timeout.stop()
            return result
        with patch.object(QMessageBox, 'exec', click_change), patch.object(self.window, 'open_options') as settings:
            self.window.failed(engine.RecoveryFolderError('/old-drive/recovery', 'Permission denied'))
            self.app.processEvents()
            settings.assert_called_once_with(focus_recovery=True)

    def test_cleared_recovery_path_is_not_refilled_by_compare(self):
        self.window.recovery.setText("")
        self.window.compared(self.plan())
        self.assertEqual(self.window.recovery.text(), "")

    def test_recovery_defaults_on_with_standard_folder(self):
        self.assertTrue(self.window.recovery_enabled.isChecked())
        self.assertEqual(Path(self.window.recovery.text()), Path.home() / ".local/share/SyncShallot/recovery")

    def test_switching_recovery_off_clears_isolation_and_is_remembered(self):
        plan = self.plan()
        self.window.compared(plan)
        extra = next(r for r in plan.rows if r.path == "film-720p")
        extra.action = "isolate"
        isolate = self.window.batch_action.findData("isolate")
        self.window.batch_action.setCurrentIndex(isolate)
        self.window.recovery_enabled.setChecked(False)
        self.assertEqual(extra.action, "skip")
        self.assertFalse(self.window.recovery.isEnabled())
        self.assertFalse(self.window.recovery_browse.isEnabled())
        self.assertFalse(self.window.batch_action.model().item(isolate).isEnabled())
        self.assertNotEqual(self.window.batch_action.currentData(), "isolate")
        self.assertEqual(self.window.recovery_help.text(), self.window.tr("recovery_off_help"))
        self.assertIsNone(self.window.recovery_folder())
        self.window.save_settings()
        reopened = MainWindow(self.settings)
        self.assertFalse(reopened.recovery_enabled.isChecked())
        reopened.close()
        reopened.deleteLater()

    def test_batch_isolate_is_ignored_while_recovery_is_off(self):
        plan = self.plan()
        self.window.compared(plan)
        self.window.recovery_enabled.setChecked(False)
        self.window.views[0].selectAll()
        self.window.batch_action.setCurrentIndex(self.window.batch_action.findData("isolate"))
        self.window.apply_actions()
        self.assertFalse(any(r.action == "isolate" for r in plan.rows))

    def test_batch_action_on_nested_folder_includes_contents_and_missing_parents(self):
        from pathlib import PureWindowsPath
        plan = self.plan()
        (self.base / "nas/Photos/2023/May").mkdir(parents=True)
        (self.base / "nas/Photos/2023/May/a.jpg").write_bytes(b"photo")
        plan = engine.compare(plan.left, plan.right)
        self.window.compared(plan)
        for row in plan.rows:
            row.action = "skip"
        index = next(i for i, r in enumerate(plan.rows) if r.path == "Photos/2023")
        self.window.views[0].selectRow(self.window.proxy.mapFromSource(self.window.model.index(index, 0)).row())
        self.window.batch_action.setCurrentIndex(self.window.batch_action.findData("copy_right"))
        # Windows path rules, so this is guarded on every platform.
        with patch("syncshallot.app.Path", PureWindowsPath):
            self.window.apply_actions()
        self.assertEqual({r.path for r in plan.rows if r.action == "copy_right"},
                         {"Photos", "Photos/2023", "Photos/2023/May", "Photos/2023/May/a.jpg"})

    def test_tooltip_shows_markup_in_names_literally(self):
        plan = self.plan()
        plan.rows[0].path = '<img src="/dev/zero">'
        self.window.compared(plan)
        tooltip = self.window.model.data(self.window.model.index(0, 0), Qt.ItemDataRole.ToolTipRole)
        self.assertNotIn("<img", tooltip)
        self.assertIn("&lt;img", tooltip)

    def test_unreadable_and_leftover_rows_are_shown_without_invented_details(self):
        plan = self.plan()
        leftover = plan.right / (".syncshallot-" + "0" * 32 + ".tmp")
        leftover.write_bytes(b"half")
        plan = engine.compare(plan.left, plan.right)
        plan.rows.append(engine.Row("lost+found", "unreadable", None, engine.UNREADABLE))
        self.window.compared(plan)
        last = len(plan.rows) - 1
        cells = [self.window.model.data(self.window.model.index(last, col)) for col in (4, 5, 6)]
        self.assertEqual(cells, ["—", "—", self.window.tr("unreadable")])
        self.assertEqual(allowed_actions(plan, plan.rows[last]), ["skip"])
        row = next(r for r in plan.rows if r.path == leftover.name)
        self.assertEqual(allowed_actions(plan, row), ["skip", "isolate", "delete"])

    def test_deletion_permission_comes_from_the_typed_confirmation(self):
        plan = self.plan()
        next(r for r in plan.rows if r.path == "film-720p").action = "delete"
        self.window.recovery.setText(str(self.base / "history"))
        # The automatic comparison afterwards needs both folders.
        self.window.left.setText(str(plan.left))
        self.window.right.setText(str(plan.right))
        for typed, exists in (("", True), ("DELETE", False)):
            self.window.compared(plan)
            def accept(dialog):
                dialog.deletion.setText(typed)
                return Review.DialogCode.Accepted
            with patch.object(Review, "exec", accept), patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok):
                self.window.review()
                self.wait_worker()
            self.assertEqual((self.base / "usb/film-720p").exists(), exists)

    def test_profile_with_another_recovery_folder_needs_consent(self):
        import json
        profile = self.base / "profile.json"
        current = str(self.base / "history")
        self.window.recovery.setText(current)
        data = dict(self.window.profile(), left="/source")
        questions = []
        def answer(key):
            def click(dialog):
                questions.append(dialog.informativeText())
                next(b for b in dialog.buttons() if b.text() == self.window.tr(key)).click()
            return click
        for recovery, key, expected, asked in ((current, None, current, 0),
                ("/elsewhere", "profile_recovery_keep", current, 1),
                ("/elsewhere", "profile_recovery_use", "/elsewhere", 2)):
            profile.write_text(json.dumps(dict(data, recovery=recovery)))
            self.window.left.setText("")
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(profile), "")), \
                    patch.object(QMessageBox, "exec", answer(key)):
                self.window.load_profile()
            self.assertEqual(self.window.recovery.text(), expected)
            self.assertEqual(self.window.left.text(), "/source")
            self.assertEqual(len(questions), asked)
        self.assertIn("/elsewhere", questions[0])
        self.assertIn(current, questions[0])

    def test_review_without_recovery_warns_that_overwrites_are_final(self):
        plan = self.plan()
        tr = Translator("nl")
        dialog = Review(plan, None, tr)
        texts = [label.text() for label in dialog.findChildren(QLabel)]
        self.assertIn(tr("review_help_no_recovery"), texts)
        self.assertIn(tr("recovery") + ": " + tr("recovery_disabled"), texts)
        table = dialog.findChild(QTableWidget)
        self.assertEqual(table.horizontalHeaderItem(2).text(), tr("overwrite_no_recovery"))
        dialog.close()

    def test_full_async_overwrite_without_recovery(self):
        a, b = self.base / "nas", self.base / "usb"
        a.mkdir()
        b.mkdir()
        (a / "film").write_bytes(b"new")
        (b / "film").write_bytes(b"old!")
        self.window.left.setText(str(a))
        self.window.right.setText(str(b))
        self.window.recovery.setText(str(self.base / "history"))
        self.window.recovery_enabled.setChecked(False)
        self.window.start_compare()
        self.wait_worker()
        with patch.object(Review, "exec", return_value=Review.DialogCode.Accepted):
            self.window.review()
        self.wait_worker()
        self.assertEqual((b / "film").read_bytes(), b"new")
        self.assertFalse((self.base / "history").exists())
        self.assertIn(self.window.tr("done_no_recovery", count=1), self.window.log.toPlainText())

    def test_recovery_space_error_names_size_and_offers_change_button(self):
        self.window.compared(self.plan())
        dialogs = []
        def capture(dialog):
            dialogs.append(dialog)
            return QMessageBox.StandardButton.Ok
        with patch.object(QMessageBox, 'exec', capture):
            self.window.failed(engine.RecoverySpaceError('/home/user/.local/share/SyncShallot/recovery', 213582348288))
        dialog = dialogs[0]
        self.assertEqual(dialog.text(), self.window.tr('recovery_space_error'))
        self.assertIn('198.91 GiB', dialog.informativeText())
        self.assertIn('/home/user/.local/share/SyncShallot/recovery', dialog.informativeText())
        self.assertTrue(any(button.text() == self.window.tr('recovery_change') for button in dialog.buttons()))

    def test_button_focus_frame_is_solid_and_compare_starts_focused(self):
        self.assertNotIn("dashed", self.app.styleSheet())
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()
        self.assertIs(self.window.focusWidget(), self.window.compare_button)

    def test_execution_progress_shows_speed_and_remaining_time(self):
        from syncshallot.progress import Estimator
        clock = [0.0]
        self.window.estimator = Estimator(total=200 * 1024 * 1024 * 1024, clock=lambda: clock[0])
        mib = 1024 * 1024
        self.window.show_progress((0, 2, engine.FileProgress("copy", "big.vhdx", 0, 2048 * mib)))
        self.assertNotIn("/s", self.window.file_progress.format())
        self.assertNotIn("nog ca.", self.window.progress.format())
        clock[0] = 10
        self.window.show_progress((0, 2, engine.FileProgress("copy", "big.vhdx", 1024 * mib, 2048 * mib)))
        self.assertIn("102.40 MiB/s", self.window.file_progress.format())
        # 199 GiB left at 102.4 MiB/s is 1990 seconds.
        self.assertIn("nog ca. 33 min", self.window.progress.format())
        self.assertTrue(self.window.progress.format().startswith("Totaal · 0 van 2 acties voltooid"))
        self.assertTrue(self.window.file_progress.format().startswith("Huidig bestand · Kopiëren · "))
        self.assertEqual(self.window.progress.maximum(), 1000)
        self.assertEqual(self.window.progress.value(), 5)

    def test_readable_duration(self):
        from syncshallot.app import readable_duration
        tr = Translator("nl")
        self.assertEqual(readable_duration(20, tr), "minder dan een minuut")
        self.assertEqual(readable_duration(29 * 60 + 40, tr), "30 min")
        self.assertEqual(readable_duration(72 * 60, tr), "1 u 12 min")

    def test_stop_by_user_is_reported_in_the_interface_language(self):
        try:
            try:
                raise engine.Cancelled("cancelled")
            except engine.Cancelled as cancelled:
                raise engine.SafetyError("cancelled\nCompleted: 2/8") from cancelled
        except engine.SafetyError as error:
            wrapped = error
        with patch.object(QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Ok):
            self.window.failed(wrapped)
        log = self.window.log.toPlainText()
        self.assertIn("Gestopt op jouw verzoek.\nCompleted: 2/8", log)
        self.assertNotIn("cancelled", log)

    def test_frames_and_their_contents_share_an_outer_and_inner_line(self):
        self.window.resize(1440, 900)
        self.window.show()
        self.app.processEvents()
        def left(widget):
            return widget.mapTo(self.window, widget.rect().topLeft()).x()
        def right(widget):
            return left(widget) + widget.width() - 1
        w = self.window
        frames_left = [w.path_groups[0], *w.choice_groups[:1], w.action_bar, w.batch_bar, w.views[0]]
        frames_right = [w.path_groups[1], w.choice_groups[1], w.action_bar, w.progress_group, w.views[1]]
        outer_left, outer_right = left(w.path_groups[0]), right(w.path_groups[1])
        self.assertEqual({left(f) for f in frames_left}, {outer_left})
        self.assertEqual({right(f) for f in frames_right}, {outer_right})
        inner_left = left(w.left)
        for widget in (w.mode, w.compare_button, w.batch_action):
            self.assertEqual(left(widget), inner_left, widget)
        inner_right = right(w.browse_buttons[1])
        for widget in (w.method, w.filter, w.stop_button, w.duplicates_button):
            self.assertEqual(right(widget), inner_right, widget)
        # The middle: left column boxes end and right column boxes start at the same places.
        for top, bottom in ((w.path_groups[0], w.choice_groups[0]), (w.path_groups[0], w.batch_bar)):
            self.assertEqual(right(top), right(bottom))
        for top, bottom in ((w.path_groups[1], w.choice_groups[1]), (w.path_groups[1], w.progress_group)):
            self.assertEqual(left(top), left(bottom))
        self.assertEqual(right(w.browse_buttons[0]), right(w.batch_apply))
        self.assertEqual(w.batch_apply.width(), w.stop_button.width())
        self.assertEqual(w.filter.width(), w.duplicates_button.width())
        # The last column fills each pane, so the grid reaches the frame.
        for view in w.views:
            self.assertTrue(view.horizontalHeader().stretchLastSection())
        # Columns match the result panes within the splitter handle.
        self.assertLessEqual(abs(left(w.path_groups[1]) - left(w.views[1])), 3)

    def test_progress_bars_stay_in_place_and_show_idle_text(self):
        self.window.show()
        self.app.processEvents()
        height = self.window.progress_group.height()
        for bar in (self.window.file_progress, self.window.progress):
            self.assertTrue(bar.isVisible())
        self.assertEqual(self.window.file_progress.format(), "Huidig bestand · geen taak actief")
        self.assertEqual(self.window.progress.format(), "Totaal · geen taak actief")
        self.window.set_busy(True)
        self.window.show_progress((1, 4, engine.FileProgress("copy", "a", 10, 100)))
        self.app.processEvents()
        self.assertEqual(self.window.progress_group.height(), height)
        self.window.set_busy(False)
        self.assertEqual(self.window.progress.format(), "Totaal · geen taak actief")
        self.assertEqual(self.window.progress.value(), 0)

    def test_horizontal_scrollbars_only_when_columns_overflow_and_on_both_panes(self):
        self.window.resize(1440, 900)
        self.window.show()
        self.app.processEvents()
        # Create a fitting layout using the available native window size.
        for view in self.window.views:
            for column in range(view.horizontalHeader().count()):
                view.setColumnWidth(column, view.viewport().width() // 8)
        self.app.processEvents()
        self.window.sync_horizontal_scrollbars()
        off = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        self.assertEqual([v.horizontalScrollBarPolicy() for v in self.window.views], [off, off])
        view = self.window.views[0]
        fitting = view.columnWidth(0)
        view.setColumnWidth(0, view.viewport().width() + 100)
        self.window.sync_horizontal_scrollbars()
        on = Qt.ScrollBarPolicy.ScrollBarAlwaysOn
        self.assertEqual([v.horizontalScrollBarPolicy() for v in self.window.views], [on, on])
        view.setColumnWidth(0, fitting)
        self.window.sync_horizontal_scrollbars()
        self.assertEqual([v.horizontalScrollBarPolicy() for v in self.window.views], [off, off])

    def test_worker_preserves_recovery_error_context(self):
        error = engine.RecoveryFolderError('/old-drive/recovery', 'Permission denied')
        def fail(*_):
            raise error
        worker = Worker(fail)
        errors = []
        worker.failed.connect(errors.append)
        worker.run()
        self.assertEqual(errors, [error])
        worker.deleteLater()

    def test_settings_and_language_are_in_options_menu_not_above_results(self):
        self.window.show()
        self.app.processEvents()
        self.assertTrue(self.window.options_dialog.isAncestorOf(self.window.unlock))
        self.assertTrue(self.window.options_dialog.isAncestorOf(self.window.recovery))
        self.assertTrue(self.window.options_dialog.isAncestorOf(self.window.excludes))
        self.assertFalse(self.window.unlock.isVisible())
        self.assertFalse(self.window.scan_note.isVisible())
        self.assertIn(self.window.settings_action, self.window.options_menu.actions())
        self.assertIn(self.window.language_menu.menuAction(), self.window.options_menu.actions())
        self.assertEqual(set(self.window.language_actions), set(LANGUAGES))
        self.window.set_busy(True)
        self.assertFalse(self.window.options_menu.isEnabled())
        self.window.set_busy(False)
        self.assertTrue(self.window.options_menu.isEnabled())

    def test_language_menu_changes_language_and_keeps_protection_default(self):
        self.window.language_actions['en'].trigger()
        replacement = self.app.window
        self.assertEqual(replacement.tr.language, 'en')
        self.assertFalse(replacement.unlock.isChecked())
        self.assertEqual(replacement.mode.currentData(), 'left_to_right')
        replacement.close()
        replacement.deleteLater()
        self.app.window = None

    def test_help_menu_f1_opens_reusable_nonmodal_manual_during_task(self):
        self.assertEqual(self.window.manual_action.shortcut().toString(), 'F1')
        self.window.set_busy(True)
        self.window.manual_action.trigger()
        manual = self.window.manual_window
        self.assertIsNotNone(manual)
        self.assertFalse(manual.isModal())
        self.assertTrue(manual.isVisible())
        manual.close()
        self.window.manual_action.trigger()
        self.assertIs(self.window.manual_window, manual)
        self.assertTrue(manual.isVisible())


if __name__ == "__main__":
    unittest.main()
