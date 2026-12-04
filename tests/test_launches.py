"""6.0.11: raketlanceringen (Launch Library 2) — ophalen, rustig aan doen, volgen en melden."""

import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

NOW = dt.datetime(2026, 12, 4, 12, 0, tzinfo=dt.timezone.utc)


def ll2(id_, name, prov, net, status="Go", abbr="", **kw):
    """Een lancering zoals LL2 hem in mode=normal geeft (alleen wat HAMIOS leest)."""
    return {
        "id": id_, "name": name, "net": net.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": {"abbrev": status, "name": {"Go": "Go for Launch"}.get(status, status)},
        "net_precision": {"abbrev": "MIN"},
        "launch_service_provider": {"name": prov, "abbrev": abbr},
        "rocket": {"configuration": {"name": name.split("|")[0].strip(),
                                     "full_name": name.split("|")[0].strip() + " Block 5"}},
        "mission": {"name": name.split("|")[1].strip(), "type": "Communications",
                    "description": "Test mission.", "orbit": {"abbrev": "LEO"}},
        "pad": {"name": "SLC-40", "latitude": "28.56", "longitude": "-80.57",
                "location": {"name": "Cape Canaveral, FL, USA"}},
        "webcast_live": False, "failreason": "", **kw,
    }


def body(*launches) -> bytes:
    return json.dumps({"count": len(launches), "results": list(launches)}).encode()


UP = body(
    ll2("a", "Falcon 9 | Starlink 12-3", "SpaceX", NOW + dt.timedelta(minutes=45), abbr="SpX"),
    ll2("b", "Electron | Kinéis", "Rocket Lab", NOW + dt.timedelta(hours=5), abbr="RL"),
    ll2("c", "SLS Block 1 | Artemis III", "National Aeronautics and Space Administration",
        NOW + dt.timedelta(days=20), status="TBD", abbr="NASA"),
)
PREV = body(
    ll2("p1", "Falcon 9 | Transporter-15", "SpaceX", NOW - dt.timedelta(hours=2), status="Success", abbr="SpX"),
    ll2("p2", "Long March 2D | Yaogan", "China Aerospace Science and Technology Corporation",
        NOW - dt.timedelta(hours=3), status="Failure", abbr="CASC"),
)


class LaunchLogicTests(unittest.TestCase):

    def setUp(self):
        from modules import launches as LS
        self.LS = LS
        self.tmp = tempfile.mkdtemp(prefix="h6launch_")
        self._p = mock.patch.object(LS, "CACHE_FILE", os.path.join(self.tmp, "launches.json"))
        self._p.start()
        self.calls = []

    def tearDown(self):
        self._p.stop()

    def _get(self, url, timeout, used=0):
        if "api-throttle" in url:                                    # telt niet mee
            return json.dumps({"your_request_limit": 15, "current_use": used, "next_use_secs": 900}).encode()
        self.calls.append(url)
        return UP if "upcoming" in url else PREV

    def test_compact_fields(self):
        x = self.LS.parse(UP)[0]
        self.assertEqual(x["rocket"], "Falcon 9 Block 5")
        self.assertEqual(x["mission"], "Starlink 12-3")
        self.assertEqual(x["provider"], "SpaceX")
        self.assertEqual(x["status"], "Go")
        self.assertEqual(x["orbit"], "LEO")
        self.assertEqual(x["location"], "Cape Canaveral, FL, USA")
        self.assertAlmostEqual(x["lat"], 28.56)
        self.assertEqual(self.LS.parse_iso(x["net"]), NOW + dt.timedelta(minutes=45))

    def test_two_requests_then_rest(self):
        t0 = NOW.timestamp()
        cache, ok = self.LS.fetch({}, http_get=self._get, now=t0)
        self.assertTrue(ok)
        self.assertEqual(len(self.calls), 2)                 # komend + recent
        self.assertEqual([x["id"] for x in self.LS.upcoming(cache)], ["a", "b", "c"])
        self.assertEqual([x["id"] for x in self.LS.recent(cache)], ["p1", "p2"])
        _c2, ok2 = self.LS.fetch(cache, http_get=self._get, now=t0 + 60)    # te vroeg: geen verzoek
        self.assertFalse(ok2)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.LS.load_cache()["upcoming"][0]["id"], "a")   # bewaard
        self.assertFalse(self.LS.is_due(cache, 30, now=t0 + 15 * 60))
        self.assertTrue(self.LS.is_due(cache, 30, now=t0 + 30 * 60))
        self.assertFalse(self.LS.is_due(cache, 0, now=t0 + 99 * 3600))      # 0 = bron uit

    def test_refusal_backs_off_an_hour(self):
        from modules import tle_sources as TS

        def refuse(url, timeout):
            if "api-throttle" in url:
                raise TS._FetchError("HTTP 500")             # throttle-vraag mislukt: gewoon proberen
            self.calls.append(url)
            raise TS._FetchError("HTTP 429", hard=True)
        t0 = NOW.timestamp()
        cache, ok = self.LS.fetch({}, http_get=refuse, now=t0)
        self.assertFalse(ok)
        self.assertEqual(len(self.calls), 1)                 # na de eerste weigering stoppen
        self.assertEqual(cache["error"], "limit")
        self.assertGreaterEqual(self.LS.seconds_until_allowed(cache, t0), 3500)   # geen wachttijd opgegeven: 1 uur
        self.LS.fetch(cache, http_get=refuse, now=t0 + 600)
        self.assertEqual(len(self.calls), 1)

    def test_retry_after_is_used(self):
        from modules import tle_sources as TS

        def refuse(url, timeout):
            if "api-throttle" in url:
                return b"{}"
            raise TS._FetchError("HTTP 429", hard=True, retry_after=1408)
        t0 = NOW.timestamp()
        cache, _ok = self.LS.fetch({}, http_get=refuse, now=t0)
        self.assertAlmostEqual(self.LS.seconds_until_allowed(cache, t0), 1438, delta=1)

    def test_full_limit_means_no_request(self):
        t0 = NOW.timestamp()
        cache, ok = self.LS.fetch({}, http_get=lambda u, tm: self._get(u, tm, used=14), now=t0)  # 1 over, 2 nodig
        self.assertFalse(ok)
        self.assertEqual(self.calls, [])
        self.assertEqual(cache["error"], "limit")
        self.assertAlmostEqual(self.LS.seconds_until_allowed(cache, t0), 930, delta=1)

    def test_previous_less_often(self):
        t0 = NOW.timestamp() - 4 * 3600                     # niets in 'upcoming' gaat voorbij T-0
        cache, _ = self.LS.fetch({}, http_get=self._get, now=t0)
        self.assertEqual(len(self.calls), 2)
        cache, ok = self.LS.fetch(cache, http_get=self._get, now=t0 + 30 * 60)
        self.assertTrue(ok)
        self.assertEqual(len(self.calls), 3)                 # alleen 'upcoming'
        self.assertTrue(cache["previous"])                   # oude uitslagen blijven
        self.LS.fetch(cache, http_get=self._get, now=t0 + 2 * 3600 + 60)
        self.assertEqual(len(self.calls), 5)                 # 2 uur later: weer beide

    def test_previous_after_followed_t0(self):
        t0 = NOW.timestamp()
        cache, _ = self.LS.fetch({}, http_get=self._get, now=t0)   # 'a' gaat om NOW+45 min
        self.assertFalse(self.LS.need_previous(cache, t0 + 30 * 60))
        self.assertTrue(self.LS.need_previous(cache, t0 + 70 * 60))   # 20 min na T-0 van 'a'

    def test_providers_and_follow(self):
        cache, _ = self.LS.fetch({}, http_get=self._get, now=NOW.timestamp())
        rows = cache["upcoming"] + cache["previous"]
        self.assertEqual(self.LS.providers(rows)[0], "SpaceX")
        self.assertTrue(self.LS.is_followed(rows[1], ["b"], []))
        self.assertTrue(self.LS.is_followed(rows[0], [], ["SpaceX"]))
        self.assertFalse(self.LS.is_followed(rows[1], [], ["SpaceX"]))
        self.assertEqual(self.LS.next_followed(cache, [], ["SpaceX"], NOW)["id"], "a")
        self.assertEqual(self.LS.next_followed(cache, ["c"], [], NOW)["id"], "c")

    def test_countdown(self):
        self.assertEqual(self.LS.countdown(NOW + dt.timedelta(minutes=9, seconds=12), NOW), "T-00:09:12")
        self.assertEqual(self.LS.countdown(NOW + dt.timedelta(days=2, hours=4), NOW), "T-2d 04:00:00")
        self.assertEqual(self.LS.countdown(NOW - dt.timedelta(seconds=90), NOW), "T+00:01:30")

    def test_alerts_at_60_and_10_minutes_once(self):
        cache, _ = self.LS.fetch({}, http_get=self._get, now=NOW.timestamp())
        sent = set()
        early = self.LS.due_alerts(cache, [], ["SpaceX"], sent, NOW - dt.timedelta(minutes=30))
        self.assertEqual([(k, x["id"]) for k, x, _m in early],
                         [("result", "p1")])                         # T-75: alleen de uitslag van p1
        got = self.LS.due_alerts(cache, [], ["SpaceX"], sent, NOW)    # T-45
        self.assertEqual([(k, x["id"], m) for k, x, m in got], [("soon", "a", 45)])
        self.assertEqual(self.LS.due_alerts(cache, [], ["SpaceX"], sent, NOW + dt.timedelta(minutes=5)), [])
        t10 = self.LS.due_alerts(cache, [], ["SpaceX"], sent, NOW + dt.timedelta(minutes=36))
        self.assertEqual([(k, x["id"], m) for k, x, m in t10], [("soon", "a", 9)])
        self.assertEqual(self.LS.due_alerts(cache, [], ["SpaceX"], sent, NOW + dt.timedelta(minutes=40)), [])

    def test_not_followed_no_alert(self):
        cache, _ = self.LS.fetch({}, http_get=self._get, now=NOW.timestamp())
        self.assertEqual(self.LS.due_alerts(cache, [], [], set(), NOW), [])
        bad = self.LS.due_alerts(cache, ["p2"], [], set(), NOW)
        self.assertEqual([(k, x["id"]) for k, x, _m in bad], [("result", "p2")])

    def test_source_listed_and_can_be_off(self):
        from hud import sources as SRC
        s = SRC.BY_KEY["launches"]
        self.assertTrue(s.can_off)
        self.assertGreaterEqual(s.lo, 15)                     # gratis API: max 15 verzoeken per uur

        class C:
            source_intervals = {"launches": 0}
        self.assertEqual(SRC.minutes(C(), "launches"), 0)


class LaunchPanelTests(unittest.TestCase):

    def _core(self, cache):
        from PySide6.QtCore import QObject, Signal

        class Cfg:
            launch_follow = []
            launch_follow_prov = ["SpaceX"]
            source_intervals = {}

        class FakeCore(QObject):
            launches_updated = Signal()
            intervals_changed = Signal()

            def __init__(self):
                super().__init__()
                self.cfg = Cfg()
                self.launches = cache

            def follow_launch(self, launch_id="", provider="", on=True):
                for attr, val in (("launch_follow", launch_id), ("launch_follow_prov", provider)):
                    if val:
                        cur = [x for x in getattr(self.cfg, attr) if x != val]
                        setattr(self.cfg, attr, cur + [val] if on else cur)
                self.launches_updated.emit()
        return FakeCore()

    def test_panel_lists_filters_and_follows(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules import launches as LS
        from hud.launches_panel import LaunchesWidget, STAR_ON, STAR_OFF, FOLLOWED
        later = dict(LS.parse(UP)[1], net=(dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3))
                     .strftime("%Y-%m-%dT%H:%M:%SZ"))
        cache = {"upcoming": LS.parse(UP)[:1] + [later] + LS.parse(UP)[2:], "previous": LS.parse(PREV)}
        core = self._core(cache)
        w = LaunchesWidget(core)
        self.assertEqual(w.table.rowCount(), 3)
        stars = [w.table.item(r, 0).text() for r in range(3)]
        self.assertEqual(stars.count(STAR_ON), 1)                    # alleen de SpaceX-lancering
        r_b = [x["id"] for x in w.rows].index("b")
        self.assertTrue(w.table.item(r_b, 1).text().startswith("T-"))   # binnen 24 uur: aftellen
        w._clicked(r_b, 0)                                           # ster: Electron volgen
        self.assertIn("b", core.cfg.launch_follow)
        self.assertEqual([w.table.item(r, 0).text() for r in range(3)].count(STAR_ON), 2)
        w.filter.setCurrentIndex(w.filter.findData(FOLLOWED))
        self.assertEqual(sorted(x["id"] for x in w.rows), ["a", "b"])
        w.filter.setCurrentIndex(w.filter.findData("Rocket Lab"))
        self.assertEqual([x["id"] for x in w.rows], ["b"])
        w._clicked(0, 2)
        self.assertIn("Electron", w.detail.text())
        self.assertTrue(w.btn_follow.isChecked())
        w.btn_prov.click()                                           # alle Rocket Lab volgen
        self.assertIn("Rocket Lab", core.cfg.launch_follow_prov)
        w.set_mode("recent")
        w.filter.setCurrentIndex(w.filter.findData("__all__"))
        self.assertEqual([x["id"] for x in w.rows], ["p1", "p2"])
        self.assertEqual(w.table.item(1, 0).text(), STAR_OFF)

    def test_panel_says_when_source_is_off(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from hud.launches_panel import LaunchesWidget
        from hud.strings import t
        core = self._core({})
        core.cfg.source_intervals = {"launches": 0}
        w = LaunchesWidget(core)
        self.assertEqual(w.detail.text(), t("launch.off"))
        core.cfg.source_intervals = {}
        w.refresh()
        self.assertEqual(w.detail.text(), t("launch.none"))
        import time
        core.launches = {"error": "limit", "backoff_until": time.time() + 600}
        w.refresh()
        self.assertIn("15", w.detail.text())                         # limiet bereikt + tijdstip



class LaunchMapTests(unittest.TestCase):
    """6.0.12: T-0-melding, lanceerplaats en geschatte baan op de kaart."""

    def test_azimuth_from_orbit(self):
        from modules import launch_track as LT
        self.assertAlmostEqual(LT.azimuth(28.5, 51.64), 44.9, delta=0.3)          # Florida → ISS: noordoost
        self.assertAlmostEqual(LT.azimuth(34.7, 97.6), 189.3, delta=0.5)         # Vandenberg → SSO: zuid
        self.assertEqual(LT.azimuth(28.5, None), 90.0)                           # onbekend: oost
        self.assertEqual(LT.azimuth(45.0, 20.0), 90.0)                           # inclinatie < breedte: oost
        self.assertAlmostEqual(LT.azimuth(28.5, 51.64, southward=True), 135.1, delta=0.3)
        g = LT.for_launch({"lat": 34.63, "lon": -120.61, "pad": "SLC-4E",
                           "location": "Vandenberg SFB, CA, USA", "orbit": "LEO", "mission": "Starlink"})
        self.assertEqual(g["az"], 180.0)                                         # Vandenberg zonder baan: zuid
        self.assertIsNone(LT.for_launch({"lat": None, "lon": None}))

    def test_track_moves_downrange(self):
        from modules import launch_track as LT
        lat, lon, az = 28.56, -80.58, 44.9
        la0, lo0 = LT.position(lat, lon, az, 0)
        self.assertAlmostEqual(la0, lat, places=6)
        self.assertAlmostEqual(lo0, lon, places=6)
        la, lo = LT.position(lat, lon, az, LT.ASCENT_S)
        self.assertGreater(la, lat + 8)                                          # ~1900 km noordoost
        self.assertGreater(lo, lon + 8)
        self.assertAlmostEqual(LT.downrange_km(LT.ASCENT_S), LT.ASCENT_KM)
        self.assertLess(LT.downrange_km(60), 30)                                 # eerst langzaam
        pts = LT.track(lat, lon, az)
        self.assertEqual(len(pts), LT.TRACK_S // 20 + 1)
        self.assertTrue(all(-90 <= a <= 90 and -180 <= b < 180 for a, b in pts))

    def _cache(self, offset_min, status="Go"):
        from modules import launches as LS
        x = dict(LS.parse(UP)[0], status=status,
                 net=(NOW + dt.timedelta(minutes=offset_min)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        return {"upcoming": [x], "previous": []}

    def test_liftoff_alert_once(self):
        from modules import launches as LS
        cache, sent = self._cache(-1), set()
        got = LS.due_alerts(cache, [], ["SpaceX"], sent, NOW)
        self.assertEqual([(k, x["id"]) for k, x, _m in got], [("liftoff", "a")])
        self.assertEqual(LS.due_alerts(cache, [], ["SpaceX"], sent, NOW + dt.timedelta(minutes=2)), [])
        self.assertEqual(LS.due_alerts(self._cache(-1, "TBC"), [], ["SpaceX"], set(), NOW), [])   # tijd onzeker
        self.assertEqual(LS.due_alerts(self._cache(-30), [], ["SpaceX"], set(), NOW), [])         # te laat
        self.assertEqual(LS.due_alerts(cache, [], [], set(), NOW), [])                            # niet gevolgd

    def _layer(self, cache, follow=("SpaceX",)):
        from PySide6.QtCore import QObject, Signal
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from hud.launch_layer import LaunchLayer

        class Cfg:
            launch_follow = []
            launch_follow_prov = list(follow)
            launch_map = True

        class FakeCore(QObject):
            launches_updated = Signal()

            def __init__(self):
                super().__init__()
                self.cfg, self.launches = Cfg(), cache
        core = FakeCore()
        lay = LaunchLayer(core)
        lay._timer.stop()
        return lay

    def test_layer_shows_followed_around_t0(self):
        lay = self._layer(self._cache(30))
        it = lay.collect(NOW)
        self.assertEqual(len(it), 1)
        self.assertFalse(it[0]["flying"])
        self.assertFalse(it[0]["pulse"])
        it = lay.collect(NOW + dt.timedelta(minutes=25))                       # T-5: ring
        self.assertTrue(it[0]["pulse"])
        it = lay.collect(NOW + dt.timedelta(minutes=40))                       # T+10: vliegt (schatting)
        self.assertTrue(it[0]["flying"])
        self.assertEqual(lay.collect(NOW - dt.timedelta(hours=2)), [])         # nog ver weg
        self.assertEqual(lay.collect(NOW + dt.timedelta(hours=2)), [])         # al lang voorbij
        lay.set_on(False)
        self.assertEqual(lay.collect(NOW + dt.timedelta(minutes=25)), [])

    def test_layer_shows_chosen_launch(self):
        lay = self._layer(self._cache(60 * 24 * 5), follow=())
        self.assertEqual(lay.collect(NOW), [])
        lay.set_selected("a")
        it = lay.collect(NOW)
        self.assertEqual(len(it), 1)
        self.assertTrue(it[0]["chosen"])
        from PySide6.QtGui import QImage, QPainter
        img = QImage(400, 200, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        p.scale(400 / 4096, 200 / 2048)
        lay.items = it
        lay.paint(p, None)                                                     # tekenen gaat zonder fouten
        p.end()


if __name__ == "__main__":
    unittest.main()
