"""Listen/EiBi: inlezen, in de lucht, tijdbalk en favorieten."""

import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hud import eibi_view as EV
from hud.strings import t as t_

ROWS = [
    ["kHz:75", "Time(UTC):93", "Days:59", "ITU:49", "Station:201", "Lng:49", "Target:62", "Remarks:135"],
    ["5000", "0000-2400", "", "USA", "WWV", "E", "NAm", ""],
    ["9420", "2200-0200", "", "GRC", "Voice of Greece", "Gr", "Eu", ""],
    ["11690", "1300-1400", "67", "ARS", "Test Station", "A", "ME", ""],
]


def _utc(day, h, m=0):
    return dt.datetime(2026, 11, day, h, m, tzinfo=dt.timezone.utc)   # 23 nov 2026 = maandag


class RecTests(unittest.TestCase):

    def setUp(self):
        self.recs = EV.parse_rows(ROWS)

    def test_header_line_skipped_and_24h(self):
        self.assertEqual(len(self.recs), 3)
        wwv = self.recs[0]
        self.assertEqual((wwv.start, wwv.end), (0, 1440))
        self.assertTrue(wwv.active(_utc(23, 12)))
        self.assertEqual(wwv.segments(), [(0.0, 1.0)])

    def test_over_midnight(self):
        vog = self.recs[1]
        self.assertTrue(vog.active(_utc(23, 23, 30)))
        self.assertTrue(vog.active(_utc(24, 1, 0)))
        self.assertFalse(vog.active(_utc(23, 12)))
        self.assertEqual(len(vog.segments()), 2)

    def test_days(self):
        st = self.recs[2]                         # alleen za (6) en zo (7)
        self.assertFalse(st.active(_utc(23, 13, 30)))      # maandag
        self.assertTrue(st.active(_utc(28, 13, 30)))       # zaterdag
        txt, _c = EV.status_text(st, _utc(28, 12))
        self.assertIn("13:00", txt)


class ViewTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from unittest import mock
        from modules.config import AppConfig
        self.cfg = AppConfig()
        self.core = mock.Mock()
        self.core.cfg = self.cfg
        self.core.tune.return_value = (None, "")
        self._keep = []
        self._patch = mock.patch("hud.listen_common.save_config")
        self._patch.start()

    def tearDown(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        self._patch.stop()
        for w in self._keep:
            w.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self._keep = []

    def _eibi(self):
        from unittest import mock
        with mock.patch("hud.eibi_view.save_config"), mock.patch("modules.eibi_dialog._load_cache", return_value=[]):
            v = EV.EibiView(self.core)
        v.list = v                                       # (oude naam in deze tests)
        v.set_rows(ROWS)
        self._keep.append(v)
        return v

    def test_filter_on_air_and_search(self):
        from unittest import mock
        v = self._eibi()
        with mock.patch("hud.eibi_view.save_config"):
            v.on_air.setChecked(False)
        self.assertEqual(v.model.rowCount(), 3)
        v.search.setText("greece")
        v.apply_filter()
        self.assertEqual([r.station for r in v.model.recs], ["Voice of Greece"])

    def test_click_target_filters_and_country_codes_have_names(self):
        from modules.eibi_codes import translate_target
        self.assertTrue(translate_target("CUB"))                     # a country code as target: its name
        self.assertTrue(translate_target("Cau"))
        v = self._eibi()
        from unittest import mock
        with mock.patch("hud.eibi_view.save_config"):
            v.on_air.setChecked(False)
        row = next(i for i, r in enumerate(v.model.recs) if r.station == "Voice of Greece")
        col = EV.COLS.index("target")
        v._clicked(v.model.index(row, col))
        self.assertEqual([r.station for r in v.model.recs], ["Voice of Greece"])
        self.assertEqual(v.target.currentData(), v.model.recs[0].target_full)
        v._clicked(v.model.index(0, col))                             # again: all
        self.assertIsNone(v.target.currentData())
        self.assertEqual(v.model.rowCount(), 3)

    def test_favourite_toggle_from_detail(self):
        from hud.listen_common import SelectedPanel
        v = self._eibi()
        side = SelectedPanel(self.core)
        self._keep.append(side)
        side.set_detail(EV.detail_for(v.all[0]))
        self.assertTrue(side.tune_btn.isEnabled())
        side._toggle_fav()
        self.assertEqual(self.cfg.listen_favorites,
                         [{"khz": 5000.0, "name": "WWV", "mode": "AM", "tab": "eibi"}])
        got = []
        side.tune.connect(lambda hz, mode, what: got.append((hz, mode)))
        side._tune(0)
        self.assertEqual(got, [(5000000, "AM")])
        side._toggle_fav()
        self.assertEqual(self.cfg.listen_favorites, [])

    def test_spy_view_detail_has_all_frequencies(self):
        from hud.listen_views import SpyView
        v = SpyView(self.core)
        self._keep.append(v)
        self.assertGreater(v.model.rowCount(), 10)
        v.active_only.setChecked(True)
        self.assertTrue(all(r["_active"] for r in v.model.rows))
        r = next(r for r in v.all if len(r["_freqs"]) >= 2)
        d = v.detail(r)
        self.assertEqual(len(d["tunes"]), len(r["_freqs"]))
        self.assertIn(d["tunes"][0][2], ("AM", "USB", "CW", "FM"))
        self.assertIsNotNone(v.find(d["fav"]))

    def test_columns_resize_move_and_remember(self):
        from PySide6.QtWidgets import QHeaderView
        from hud.listen_views import DigitalView
        v = DigitalView(self.core)
        self._keep.append(v)
        hh = v.table.horizontalHeader()
        self.assertTrue(hh.sectionsMovable())
        self.assertTrue(hh.stretchLastSection())
        for i in range(hh.count()):
            self.assertEqual(hh.sectionResizeMode(i), QHeaderView.ResizeMode.Interactive)
        band = v.COLS.index("band")
        hh.resizeSection(band, 150)                              # alleen deze kolom verandert
        self.assertEqual(hh.sectionSize(band), 150)
        tune = v.COLS.index("tune")
        hh.moveSection(hh.visualIndex(tune), 0)                  # Tune naar voren
        v.table._width_timer.timeout.emit()                      # bewaren (anders na 0,6 s)
        saved = self.cfg.listen_col_widths
        self.assertEqual(saved["digital:order"][0], "tune")
        self.assertEqual(saved["digital"]["band"], 150)
        v2 = DigitalView(self.core)                              # opnieuw openen: zelfde indeling
        self._keep.append(v2)
        hh2 = v2.table.horizontalHeader()
        self.assertEqual(hh2.logicalIndex(0), tune)
        self.assertEqual(hh2.sectionSize(band), 150)
        # a column added in a later version keeps its place; the saved order of the rest stays
        from hud.listen_common import setup_table
        from PySide6.QtWidgets import QTableView
        from hud.listen_views import _Model
        cols = list(v.COLS)
        self.cfg.listen_col_widths["digital:order"] = [c for c in ["tune"] + cols if c != "region"][:len(cols) - 1]
        tv = QTableView()
        self._keep.append(tv)
        setup_table(tv, _Model(cols, {}), v.WIDTHS, cols, v.STRETCH, self.cfg, "digital")
        h3 = tv.horizontalHeader()
        got = [cols[h3.logicalIndex(i)] for i in range(h3.count())]
        self.assertEqual(got[0], "tune")
        self.assertIn("region", got)
        self.assertEqual(got.index("region"), got.index("band") + 1)

    def test_digital_view_filter_and_mode(self):
        from hud.listen_views import DigitalView
        v = DigitalView(self.core)
        self._keep.append(v)
        v.band.setCurrentIndex(v.band.findData("20m"))
        v.mode.setCurrentIndex(v.mode.findData("FT8"))
        self.assertTrue(v.model.rows)
        self.assertTrue(all(r["band"] == "20m" and r["mode"] == "FT8" for r in v.model.rows))
        d = v.detail(v.model.rows[0])
        self.assertEqual(d["tunes"][0][2], "FT8")             # radio krijgt de datamode
        self.assertEqual(d["tunes"][0][1], 14074000)


    # ── own frequencies ─────────────────────────────────────────────────────
    def _own(self):
        from modules import user_freqs as UF
        self.addCleanup(lambda: os.path.exists(UF.path()) and os.remove(UF.path()))
        e = UF.put({"khz": 6070, "name": "Radio Noordzee", "mode": "AM", "utc": UF.norm_utc("7:00-9:30"),
                    "days": "", "note": "zondag"})
        return UF, e

    def test_own_list_file_and_validation(self):
        UF, e = self._own()
        self.assertEqual(e["utc"], "0700-0930")
        self.assertEqual(UF.norm_utc("2500-0100"), "")
        self.assertEqual([x["name"] for x in UF.load()], ["Radio Noordzee"])
        e2 = UF.put(dict(e, name="Radio Northsea"))                  # same id: replaced
        self.assertEqual([x["name"] for x in UF.load()], ["Radio Northsea"])
        self.assertTrue(UF.remove(e2["id"]))
        self.assertEqual(UF.load(), [])
        self.assertTrue(os.path.basename(UF.path()) == "hamios_user_freqs.json")

    def test_own_rows_in_every_list(self):
        from unittest import mock
        from hud.listen_views import DigitalView, SpyView
        from hud import user_freqs_ui as UI
        UF, e = self._own()
        v = self._eibi()
        with mock.patch("hud.eibi_view.save_config"):
            v.on_air.setChecked(False)
        self.assertEqual([r.khz for r in v.model.recs], [5000, 6070, 9420, 11690])   # own at its place
        self.assertEqual(v.model.recs[1].user["id"], e["id"])
        v.own_bar.only.setChecked(True)
        self.assertEqual(len(v.model.recs), 1)
        d = EV.detail_for(v.model.recs[0])
        self.assertEqual(d["tunes"][0][1:], (6070000, "AM"))
        self.assertEqual(d["fav"]["user"], e["id"])
        self.assertIsNotNone(v.find(d["fav"]))
        spy, dig = SpyView(self.core), DigitalView(self.core)
        self._keep += [spy, dig]
        for w in (spy, dig):
            i = next(i for i, r in enumerate(w.model.rows) if r.get("_user"))
            self.assertEqual(w.model.rows[i]["_user"]["id"], e["id"])
            self.assertEqual(w.model.tune_hz(i), 6070000)
            self.assertIsNotNone(w.find(d["fav"]))
        names = [r["name"].lower() for r in spy.model.rows if r["_active"]]
        self.assertEqual(names, sorted(names))                                   # by name, own included
        khz = [r["_user"]["khz"] if r.get("_user") else r["_khz"] for r in dig.model.rows]
        self.assertEqual(khz, sorted(khz))                                       # by frequency, own included
        UF.put(dict(e, khz=7300))                                    # change: all lists follow
        UI.changed()
        self.assertEqual(next(r for r in spy.model.rows if r.get("_user"))["_user"]["khz"], 7300)
        own_dig = next(r for r in dig.model.rows if r.get("_user"))
        self.assertEqual((own_dig["_user"]["khz"], own_dig["band"]), (7300, "40m"))
        self.assertEqual(next(r for r in v.model.recs if r.user).khz, 7300)
        pre = v._prefill(next(r for r in v.all if r.station == "WWV"))   # copy a broadcast
        self.assertEqual((pre["khz"], pre["name"], pre["utc"]), (5000.0, "WWV", "0000-2400"))

    def test_own_frequency_lists_and_own_list_tab(self):
        from unittest import mock
        from hud.listen_views import DigitalView, SpyView, UserView
        from hud.listen_common import SelectedPanel
        from hud.user_freqs_ui import UserFreqEditor
        from hud import user_freqs_ui as UI
        UF, e = self._own()
        self.assertEqual(e["lists"], list(UF.LISTS))                       # new / old entries: everywhere
        v = self._eibi()
        with mock.patch("hud.eibi_view.save_config"):
            v.on_air.setChecked(False)
        spy, dig, own = SpyView(self.core), DigitalView(self.core), UserView(self.core)
        self._keep += [spy, dig, own]
        self.assertEqual(len(own.model.rows), 1)                            # Own list tab
        self.assertIn(t_("ufreq.list.eibi"), own.model.rows[0]["lists"])
        dlg = UserFreqEditor(UF.load()[0])                                  # edit: only Digital + Own list
        self._keep.append(dlg)
        self.assertTrue(all(cb.isChecked() for cb in dlg.lists.values()))
        dlg.lists["eibi"].setChecked(False)
        dlg.lists["spy"].setChecked(False)
        dlg.lists["image"].setChecked(False)
        dlg._ok()
        self.assertEqual(UF.load()[0]["lists"], ["digital", "user"])
        self.assertFalse(any(r.user for r in v.model.recs))
        self.assertFalse(any(r.get("_user") for r in spy.model.rows))
        self.assertTrue(any(r.get("_user") for r in dig.model.rows))
        self.assertEqual(own.model.rows[0]["lists"], t_("ufreq.list.digital"))
        dlg2 = UserFreqEditor(UF.load()[0])                                 # none ticked: says so, keeps it
        self._keep.append(dlg2)
        for cb in dlg2.lists.values():
            cb.setChecked(False)
        dlg2._ok()
        self.assertEqual(dlg2.msg.text(), t_("ufreq.need_list"))
        self.assertEqual(UF.load()[0]["lists"], ["digital", "user"])
        side = SelectedPanel(self.core)                                     # detail panel: Edit button
        self._keep.append(side)
        side.set_detail(own.own_detail(own.model.rows[0]))
        with mock.patch("hud.user_freqs_ui.open_editor") as op:
            side.edit_btn.click()
        op.assert_called_once()
        self.assertEqual(op.call_args[0][1]["id"], e["id"])
        UF.remove(e["id"])
        UI.changed()
        self.assertEqual(own.model.rows, [])
        self.assertFalse(own.empty.isHidden())                              # empty list: explains how

    def test_new_own_frequency_lands_at_its_place(self):
        from unittest import mock
        from modules import user_freqs as UF
        from hud.listen_views import DigitalView
        from hud.user_freqs_ui import UserFreqEditor
        self.addCleanup(lambda: os.path.exists(UF.path()) and os.remove(UF.path()))
        v = self._eibi()
        with mock.patch("hud.eibi_view.save_config"):
            v.on_air.setChecked(False)
        dig = DigitalView(self.core)
        self._keep.append(dig)
        v.resize(900, 600)
        v.show()
        dig.resize(900, 600)
        dig.show()
        got = []
        v.picked.connect(got.append)
        dlg = UserFreqEditor()
        self._keep.append(dlg)
        dlg.khz.setText("9400")
        dlg.name.setText("Mijn station")
        dlg._ok()
        khz = [r.khz for r in v.model.recs]
        self.assertEqual(khz, sorted(khz))
        self.assertIn("4", v.status.text().split()[2])                     # "4 of 4": own ones count too
        sel = v.table.selectionModel().selectedRows()
        self.assertEqual(len(sel), 1)
        self.assertEqual(v.model.recs[sel[0].row()].khz, 9400)          # selected, between 5000 and 9420
        self.assertEqual(got[-1]["big"], "9400 kHz")                       # detail panel follows
        dsel = dig.table.selectionModel().selectedRows()                   # other lists: also at its place
        self.assertEqual(dig.model.rows[dsel[0].row()]["_user"]["khz"], 9400)
        v.band.setCurrentIndex(next(i for i in range(v.band.count())       # 49m: 9400 filtered out, says so
                                    if v.band.itemText(i).startswith("49m")))
        ed = UserFreqEditor(UF.load()[0])
        self._keep.append(ed)
        ed._ok()
        self.assertIn(t_("ufreq.hidden_by_filter")[:10], v.status.text())
        v.hide()
        dig.hide()

    def test_editor_adds_and_deletes(self):
        from modules import user_freqs as UF
        from hud.user_freqs_ui import UserFreqEditor
        self.addCleanup(lambda: os.path.exists(UF.path()) and os.remove(UF.path()))
        dlg = UserFreqEditor()
        self._keep.append(dlg)
        dlg.khz.setText("abc")
        dlg._ok()
        self.assertTrue(dlg.msg.text())
        dlg.khz.setText("9420")
        dlg.utc.setText("25:00-26:00")
        dlg._ok()
        self.assertEqual(UF.load(), [])
        dlg.utc.setText("")
        dlg._ok()
        self.assertEqual([x["khz"] for x in UF.load()], [9420.0])
        ed = UserFreqEditor(UF.load()[0])
        self._keep.append(ed)
        ed._delete()
        self.assertEqual(UF.load(), [])

    def test_tuned_button_state(self):
        from hud import listen_common as LC
        v = self._eibi()
        LC.set_tuned(5000000)
        self.assertEqual(LC.tuned_hz(), 5000000)
        self.assertEqual(v.model.tune_hz(next(i for i, r in enumerate(v.model.recs) if r.khz == 5000)), 5000000)
        LC.set_tuned(None)
        self.assertIsNone(LC.tuned_hz())

    def test_only_the_clicked_row_of_a_frequency_is_tuned(self):
        from unittest import mock
        from hud import listen_common as LC
        v = self._eibi()
        with mock.patch("hud.eibi_view.save_config"):
            v.on_air.setChecked(False)
        v.set_rows(ROWS + [["5000", "1200-1300", "", "USA", "WWV", "E", "Eu", ""]])   # same kHz, other time/target
        rows = [i for i, r in enumerate(v.model.recs) if r.khz == 5000]
        self.assertEqual(len(rows), 2)
        tcol = EV.COLS.index("tune")
        LC.on_tune_button(v.table, v.model.index(rows[1], tcol))     # Tune clicked on the second row
        LC.set_tuned(5_000_000)
        self.assertFalse(LC.row_is_tuned(v.model, rows[0], 5_000_000))
        self.assertTrue(LC.row_is_tuned(v.model, rows[1], 5_000_000))
        LC.set_tuned(9_420_000)                                       # tuned elsewhere, then back via CAT/console
        LC.set_tuned(5_000_000)
        self.assertTrue(LC.row_is_tuned(v.model, rows[0], 5_000_000))   # no row picked: every row of the kHz
        LC.set_tuned(None)


if __name__ == "__main__":
    unittest.main()
