"""SSTV vanuit de ruimte: aankondigingen van ARISS lezen, overkomsten, meldingen en het paneel in Sats."""

import datetime as dt
import json
import os
import tempfile
import unittest
from unittest import mock

UTC = dt.timezone.utc
# zoals op ariss.org (ingekort): vier schrijfwijzen, een vooraankondiging zonder tijden, een kop met de maand voorop
PAGE = """<html><head><title>2026-01-01 SSTV x</title></head><body><h2>Upcoming SSTV events</h2>
<div>2026-11-05 Expedition 75 Series 35 &quot;Space Memories&quot;<br>Begins Monday, November 9, 2026 17:45 UTC<br>
Concludes Monday, November 16, 2026 8:15 UTC<br>Images will be transmitted at 437.550 MHz (+/- Doppler shift) using
<b>Robot 36</b> SSTV mode for 36 seconds transmission, two minutes off.</div>
<div>2026-10-19 Expedition 75 Series 34 "ARISS Hardware" Begins Thursday October 22 15:30 UTC Concludes Monday
October 26 time 17:45 UTC Images will be transmitted at 437.55 MHz, decode with Robot 36 mode</div>
<div>2026-04-09 SSTV Series 31 commemorates several space achievements The SSTV event should begin shortly after
11:15 UTC on April 10. The SSTV event should conclude around 13:55 UTC on April 14. see SSTV_Event_437.550_MHz.pdf</div>
<div>2026-03-24 SSTV Series 31 Start: April 10 (start time TBD) End: April 14 (end time TBD) Frequency: 437.55 MHz</div>
<div>12-04-2025 SSTV Series 30 Update: The RS-38S SSTV campaign is scheduled to start at 00:01 UTC December 5. The
campaign will conclude at 23:59 UTC December 13. Upcoming on 437.825 MHz in Robot 36.</div>
<div>2025-12-20 SSTV Series 29 The event begins January 3 10:00 UTC and ends January 8 at 12:00 UTC on 145.800 MHz
mode PD-120</div></body></html>""".encode()
TLE = ("1 25544U 98067A   26356.50000000  .00016717  00000-0  10270-3 0  9000",
       "2 25544  51.6400 208.9163 0006317  69.9862  25.2906 15.49560000 10000")
QTH = (52.0, 5.0)


def ev(start, hours=100, **kw):
    from modules import sstv_events as E
    return {"sat": "ISS", "norad": 25544, "start": E.iso(start), "end": E.iso(start + dt.timedelta(hours=hours)),
            "mhz": 437.55, "mode": "Robot 36", "title": "Series <x>", "url": E.ARISS_URL, **kw}


class SstvEventTests(unittest.TestCase):

    def test_ariss_page(self):
        from modules import sstv_events as E
        got = [(e["sat"], e["start"], e["end"], e["mhz"], e["mode"]) for e in E.parse_ariss(PAGE)]
        self.assertEqual(got, [
            ("RS-38S", "2025-12-05T00:01Z", "2025-12-13T23:59Z", 437.825, "Robot 36"),
            ("ISS", "2026-01-03T10:00Z", "2026-01-08T12:00Z", 145.8, "PD 120"),         # jaarwisseling
            ("ISS", "2026-04-10T11:15Z", "2026-04-14T13:55Z", 437.55, ""),
            ("ISS", "2026-10-22T15:30Z", "2026-10-26T17:45Z", 437.55, "Robot 36"),
            ("ISS", "2026-11-09T17:45Z", "2026-11-16T08:15Z", 437.55, "Robot 36")])
        self.assertIn("Space Memories", E.parse_ariss(PAGE)[-1]["title"])
        early = PAGE.replace(b"2026-11-05 Expedition", b"2026-12-28 SSTV Series 36 Start: January 9 (start time TBD) End: January 13"
                             b" (end time TBD) Frequency: 437.55 MHz Robot 36</div><div>2026-11-05 Expedition")
        new = E.parse_ariss(early)[-1]                                   # only the dates are known
        self.assertEqual((new["start"], new["end"], new["tbd"]), ("2027-01-09T00:00Z", "2027-01-13T23:59Z", True))
        self.assertEqual([e for e in E.parse_ariss(early) if e.get("tbd")], [new])          # the April one has times
        self.assertEqual(E.due_alerts([new], {}, [], dt.datetime(2027, 1, 9, 12, tzinfo=UTC)), [])
        self.assertEqual(E.parse_ariss(b"<html>something else 2026-11-05 SSTV</html>"), [])

    def test_mode_names_match_the_decoder(self):
        from modules import sstv_events as E
        from modules.imaging.sstv import MODES
        for s, want in (("PD120", "PD 120"), ("pd-90", "PD 90"), ("Robot36", "Robot 36"), ("Scottie 1", "Scottie S1"),
                        ("Scottie DX", "Scottie DX"), ("Martin 2", "Martin M2"), ("Martin M1", "Martin M1")):
            self.assertEqual(E._mode_name(E._MODE.search(s)[1]), want)
            self.assertIn(want, MODES)

    def test_own_list_goes_first_and_bad_items_are_skipped(self):
        from modules import sstv_events as E
        now = dt.datetime(2026, 11, 8, tzinfo=UTC)
        own = E.parse_own(json.dumps({"events": [
            {"start": "2026-11-10T10:00Z", "end": "2026-11-12T10:00Z", "mhz": 145.8, "mode": "PD 120"},
            {"start": "x", "end": "2026-11-12T10:00Z", "mhz": 145.8}, {"mhz": 1}, 7,
            {"start": "2026-11-12T10:00Z", "end": "2026-11-10T10:00Z", "mhz": 145.8}]}).encode())
        self.assertEqual(len(own), 1)
        cache = {"own": own, "ariss": E.parse_ariss(PAGE)}
        evs = E.events(cache, now)
        self.assertEqual([e["mhz"] for e in evs], [145.8, 437.55])                      # correctie; dan oktober
        self.assertEqual([E.state(e, now) for e in evs], ["soon", "past"])
        own[0]["off"] = True                                                            # gaat niet door
        self.assertEqual([E.state(e, now) for e in E.events(cache, now)], ["past"])
        self.assertEqual(E.parse_own(b"<html>"), [])

    def test_fetch_keeps_what_was_known(self):
        from modules import sstv_events as E

        def get(url, _timeout):
            if "hamios" in url:
                raise OSError("HTTP 404")
            return PAGE
        with mock.patch.object(E, "CACHE_FILE", os.path.join(tempfile.mkdtemp(), "c", "s.json")):
            c, ok = E.fetch({"sent": ["a"]}, get, now=1000.0)
            self.assertTrue(ok)                                                         # eigen lijst mag ontbreken
            self.assertEqual((len(c["ariss"]), c["own"], c["sent"]), (5, [], ["a"]))
            self.assertEqual(E.load_cache(), c)

            def down(url, _timeout):
                raise OSError("time-out")
            c2, ok = E.fetch(c, down, now=9000.0)
        self.assertFalse(ok)
        self.assertEqual(c2["ariss"], c["ariss"])
        self.assertFalse(E.is_due(c2, 720, now=9000.0 + 1800))                          # na een fout: een uur wachten
        self.assertTrue(E.is_due(c2, 720, now=9000.0 + 3600))
        self.assertFalse(E.is_due(c, 720, now=1000.0 + 3600))
        self.assertFalse(E.may_fetch(c, now=1000.0 + 60))

    def test_passes_only_inside_the_period(self):
        from modules import sstv_events as E
        now = dt.datetime(2026, 12, 22, 12, tzinfo=UTC)
        e = ev(now + dt.timedelta(hours=12), 36)
        self.assertEqual(E.find_tle({"x": ("bad", ""), "ISS (ZARYA)": TLE}, 25544), TLE)
        ps = E.passes(e, TLE, *QTH, now=now)
        self.assertGreater(len(ps), 2)
        a, z = E._t(e)
        for p in ps:
            self.assertTrue(p.los > a and p.aos < z and p.max_el >= E.MIN_EL)
        self.assertEqual([p.aos for p in ps], sorted(p.aos for p in ps))
        self.assertEqual(E.passes(e, None, *QTH, now=now), [])
        self.assertEqual(E.passes(ev(now + dt.timedelta(days=30)), TLE, *QTH, now=now), [])

    def test_over_the_qth(self):
        from modules import sstv_events as E
        now = dt.datetime(2026, 12, 22, 12, tzinfo=UTC)
        soon = ev(now + dt.timedelta(days=30), 48)
        self.assertTrue(E.over_qth(soon, TLE, *QTH, now=now))                           # further than PASS_DAYS ahead
        self.assertIs(E.over_qth(soon, TLE, 85.0, 5.0, now=now), False)                 # the ISS never gets there
        self.assertIsNone(E.over_qth(soon, None, *QTH, now=now))
        run = ev(now - dt.timedelta(hours=40), 40.2)                                    # running, but no pass left
        self.assertIs(E.over_qth(run, TLE, -89.0, 5.0, now=now), False)

    def test_alerts_once(self):
        from modules import sstv_events as E
        now = dt.datetime(2026, 12, 22, 12, tzinfo=UTC)
        e = ev(now + dt.timedelta(hours=30))
        sent = []
        self.assertEqual(E.due_alerts([e], {}, sent, now), [])
        self.assertEqual([a[0] for a in E.due_alerts([e], {}, sent, now + dt.timedelta(hours=7))], ["day"])
        self.assertEqual(E.due_alerts([e], {}, sent, now + dt.timedelta(hours=8)), [])
        t = now + dt.timedelta(hours=31)
        self.assertEqual([a[0] for a in E.due_alerts([e], {}, sent, t)], ["start"])
        ps = E.passes(e, TLE, *QTH, now=t)
        t = ps[0].aos - dt.timedelta(minutes=8)
        self.assertEqual([a[0] for a in E.due_alerts([e], {E.key(e): ps}, sent, t)], ["pass"])
        self.assertEqual(E.due_alerts([e], {E.key(e): ps}, list(sent), t + dt.timedelta(minutes=1)), [])


class SstvPanelTests(unittest.TestCase):

    def test_panel(self):
        from PySide6.QtCore import QObject, Signal
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from hud.sstv_panel import SstvWidget
        from hud.strings import t
        from modules import qtime as QT, sstv_events as E
        now = dt.datetime.now(UTC)

        class Cfg:
            source_intervals = {"sstv": 0}
            sstv_alerts = True

        class FakeCore(QObject):
            sstv_updated, intervals_changed, sats_changed = Signal(), Signal(), Signal()
            cfg, sstv = Cfg(), {}

            def sstv_passes(self, e):
                return E.passes(e, TLE, *QTH)

            def sstv_over_qth(self, e):
                return over.get(e["title"], True)
        over = {}
        core = FakeCore()
        w = SstvWidget(core)
        self.assertEqual(w.detail.text(), t("sstv.off"))
        core.cfg.source_intervals = {}
        w.refresh()
        self.assertEqual(w.detail.text(), t("sstv.waiting"))
        core.sstv = {"t": 1.0, "ariss": []}
        w.refresh()
        self.assertEqual(w.detail.text(), t("sstv.none"))
        core.sstv = {"t": 1.0, "ariss": [ev(now - dt.timedelta(days=20)), ev(now - dt.timedelta(hours=2))]}
        core.sstv_updated.emit()
        self.assertEqual([w.table.item(r, 3).text() for r in range(w.table.rowCount())],
                         [t("sstv.state.now"), t("sstv.state.past")])
        self.assertTrue(w.next.isHidden())                                              # one is running
        core.sstv["ariss"], keep = core.sstv["ariss"][:1], core.sstv["ariss"]
        w.refresh()
        self.assertFalse(w.next.isHidden())                                             # all over: say so
        core.sstv["ariss"] = [ev(now + dt.timedelta(days=3), tbd=True), *keep[:1]]
        w.refresh()
        self.assertTrue(w.next.isHidden())
        self.assertIn(t("sstv.tbd"), w.table.item(0, 0).text())                         # the coming one on top
        core.sstv["ariss"] = keep
        w.refresh()
        self.assertIn("437.550 · Robot 36", w.table.item(0, 2).text())
        self.assertIn("Series &lt;x&gt;", w.detail.text())                              # tekst van buiten: geen HTML
        self.assertIn(QT.zone_label(now), w.table.item(0, 0).text())                    # the time zone is named
        self.assertTrue(w.table.cellWidget(0, 4).isEnabled())
        self.assertFalse(w.table.cellWidget(1, 4).isEnabled())                          # over: grey
        self.assertEqual(w.table.cellWidget(1, 4).toolTip(), t("sstv.decode_over"))
        with mock.patch.object(SstvWidget, "window") as win:
            w.table.cellWidget(0, 4).click()
        win().open_decoder.assert_called_once_with(437_550_000, "SSTV", "FM")
        over["Series <x>"] = False                                                      # not over the QTH: left out
        w.refresh()
        self.assertEqual((w.rows, w.away), ([], 1))
        self.assertEqual(w.detail.text(), t("sstv.none_here"))
        with mock.patch("modules.config.save_config"):
            w.alerts.setChecked(False)
        self.assertFalse(core.cfg.sstv_alerts)


class IssFrequencyTests(unittest.TestCase):
    """One frequency everywhere: the Listen list follows the announcements of the SSTV panel."""

    def test_iss_mhz(self):
        from modules import sstv_events as E
        now = dt.datetime(2026, 12, 23, tzinfo=UTC)
        self.assertEqual(E.iss_mhz({}, now), 437.55)
        page = {"ariss": E.parse_ariss(PAGE)}
        self.assertEqual(E.iss_mhz(page, now), 437.55)
        page["own"] = [{**page["ariss"][-1], "start": "2027-01-02T10:00Z", "end": "2027-01-05T10:00Z", "mhz": 145.8}]
        self.assertEqual(E.iss_mhz(page, now), 145.8)                                   # the next one counts

    def test_picture_modes_follow(self):
        from PySide6.QtCore import QObject, Signal
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from hud.listen_views import PictureView
        from modules import sstv_events as E
        from modules.config import AppConfig

        class FakeCore(QObject):
            sstv_updated = Signal()
            cfg, sstv = AppConfig(), {}
        core = FakeCore()
        v = PictureView(core)
        iss = lambda: next(r for r in v.all if r["station"].startswith("ISS"))
        self.assertEqual((iss()["mhz"], v.detail(iss())["tunes"][0][1]), ("437.5500", 437_550_000))
        now = dt.datetime.now(UTC)
        core.sstv = {"own": [{"sat": "ISS", "norad": E.ISS, "start": E.iso(now), "end": E.iso(now + dt.timedelta(days=2)),
                              "mhz": 145.8, "mode": "PD 120", "title": "", "url": ""}]}
        core.sstv_updated.emit()
        self.assertEqual(iss()["mhz"], "145.8000")


class SstvCoreTests(unittest.TestCase):

    def test_off_means_no_contact(self):
        from hud import core as C
        me = mock.Mock(_sstv_busy=False, sstv={})
        me.cfg.source_intervals = {"sstv": 0}
        with mock.patch.dict(os.environ, {"HAMIOS_OFFLINE": "0"}), mock.patch.object(C.threading, "Thread") as th:
            C.Core._auto_sstv(me)
            C.Core._auto_sstv(me, force=True)
            th.assert_not_called()
            me.cfg.source_intervals = {}
            C.Core._auto_sstv(me)
            th.assert_called_once()


if __name__ == "__main__":
    unittest.main()
