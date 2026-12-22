"""6.0.11: extra satellietgroepen van CelesTrak (Landsat e.d.), rustig opgehaald."""

import datetime as _dt
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))



def _fresh(line1: str) -> str:
    """The same TLE line with yesterday's epoch and a new checksum: old TLEs are refused."""
    d = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=1)
    body = f"{line1[:18]}{d:%y%j}{line1[23:68]}"
    return body + str(sum(int(c) if c.isdigit() else c == "-" for c in body) % 10)


ISS1 = _fresh("1 25544U 98067A   26326.17166235  .00010101  00000-0  18757-3 0  9994")
ISS2 = "2 25544  51.6321 238.2738 0007393  52.3454 307.8204 15.49546258596247"
LS1, LS2 = ISS1.replace("25544", "49260"), ISS2.replace("25544", "49260")   # 'Landsat 9'


class ExtraGroupTests(unittest.TestCase):

    def setUp(self):
        from modules import tle_sources as TS
        self.TS = TS
        self.tmp = tempfile.mkdtemp(prefix="h6tle_")
        self._p = mock.patch.object(TS, "_META_FILE", os.path.join(self.tmp, "meta.json"))
        self._p.start()
        self.calls = []

    def tearDown(self):
        self._p.stop()

    def _extra_calls(self) -> int:
        return sum(u in self.TS.EXTRA_GROUPS.values() for u in self.calls)

    def _http(self, fail_extra_at: str | None = None):
        TS = self.TS

        def get(url, timeout):
            self.calls.append(url)
            if url in (TS.SATNOGS_URL, TS.AMSAT_URL):
                raise TS._FetchError("offline")
            if fail_extra_at and fail_extra_at in url:
                raise TS._FetchError("HTTP 429", hard=True)
            if "resource" in url:
                return f"LANDSAT 9\n{LS1}\n{LS2}\n".encode()
            if "stations" in url:
                return f"ISS (ZARYA)\n{ISS1}\n{ISS2}\n".encode()
            return b""
        return get

    def test_groups_are_offered(self):
        from modules.layers import TLE_GROUPS
        for g in ("Earth obs.", "Stations", "Science", "Brightest", "GNSS"):
            self.assertIn(g, TLE_GROUPS)
        self.assertIn("GROUP=resource", self.TS.EXTRA_GROUPS["Earth obs."])   # o.a. Landsat

    def test_refresh_adds_landsat_and_skips_known(self):
        old = {"ISS": [["ISS", ISS1, ISS2]]}
        with mock.patch.object(self.TS, "_http_get", side_effect=self._http()):
            cache, rep = self.TS.refresh(old)
        self.assertEqual(rep["celestrak_extra"]["status"], "ok")
        self.assertEqual(cache["Earth obs."][0][0], "LANDSAT 9")
        self.assertNotIn("Stations", cache)              # alleen de ISS, die staat al in ISS
        self.assertEqual(cache["ISS"], old["ISS"])
        self.assertFalse(self.TS.missing_extra_groups(
            {**cache, "Stations": [], "Science": [], "Brightest": [], "GNSS": []}))

    def test_once_per_day(self):
        with mock.patch.object(self.TS, "_http_get", side_effect=self._http()):
            self.TS.refresh({"ISS": [["ISS", ISS1, ISS2]]})
            n = self._extra_calls()
            self.assertEqual(n, len(self.TS.EXTRA_GROUPS))
            self.TS.refresh({"ISS": [["ISS", ISS1, ISS2]]})                          # meteen nog eens: geen verzoeken
        self.assertEqual(self._extra_calls(), n)
        self.assertGreater(self.TS.seconds_until_allowed("celestrak_extra"), 20 * 3600)

    def test_block_stops_round_and_backs_off(self):
        with mock.patch.object(self.TS, "_http_get", side_effect=self._http(fail_extra_at="stations")):
            cache, rep = self.TS.refresh({"ISS": [["ISS", ISS1, ISS2]]})
        self.assertEqual(rep["celestrak_extra"]["status"], "fail")
        self.assertEqual(self._extra_calls(), 1)   # eerste fout: stoppen
        self.assertGreaterEqual(self.TS.seconds_until_allowed("celestrak_extra"), 23 * 3600)

    def test_switched_off_source_is_never_contacted(self):
        import json
        TS = self.TS
        member = {"member": [{"name": "LANDSAT 9", "line1": LS1, "line2": LS2}]}

        def get(url, timeout):
            self.calls.append(url)
            if "search=landsat" in url:
                return json.dumps(member).encode()
            if "ivanstanojevic" in url:
                return b'{"member": []}'
            raise TS._FetchError("offline")
        TS.set_enabled({"celestrak": False, "amsat": False})
        try:
            with mock.patch.object(TS, "_http_get", side_effect=get):
                cache, rep = TS.refresh({"ISS": [["ISS", ISS1, ISS2]]})
        finally:
            TS.set_enabled({})
        self.assertFalse(any("celestrak" in u for u in self.calls))
        self.assertFalse(any(u == TS.AMSAT_URL for u in self.calls))
        self.assertEqual(rep["celestrak_extra"]["status"], "off")
        self.assertEqual(rep["tleapi"]["status"], "ok")          # CelesTrak uit: meteen de TLE API
        self.assertEqual(cache["Earth obs."][0][0], "LANDSAT 9")

    def test_all_extra_sources_off(self):
        TS = self.TS
        TS.set_enabled({"celestrak": False, "tleapi": False})
        try:
            self.assertFalse(TS.extra_due({}))
            with mock.patch.object(TS, "_http_get", side_effect=self._http()):
                TS.refresh({"ISS": [["ISS", ISS1, ISS2]]})
        finally:
            TS.set_enabled({})
        self.assertFalse(any("celestrak" in u or "ivanstanojevic" in u for u in self.calls))

    def test_fallback_when_celestrak_blocked(self):
        import json
        TS = self.TS
        member = {"member": [{"name": "LANDSAT 9", "line1": LS1, "line2": LS2}]}

        def get(url, timeout):
            self.calls.append(url)
            if url in (TS.SATNOGS_URL, TS.AMSAT_URL):
                raise TS._FetchError("offline")
            if "celestrak" in url:
                raise TS._FetchError("time-out", hard=True)      # zo ziet een IP-blokkade eruit
            if "search=landsat" in url:
                return json.dumps(member).encode()
            return b'{"member": []}'
        old = {"ISS": [["ISS", ISS1, ISS2]]}
        with mock.patch.object(TS, "_http_get", side_effect=get):
            cache, rep = TS.refresh(old)
        self.assertEqual(rep["celestrak_extra"]["status"], "fail")
        self.assertEqual(rep["tleapi"]["status"], "ok")
        self.assertEqual(cache["Earth obs."][0][0], "LANDSAT 9")
        n = len(self.calls)
        with mock.patch.object(TS, "_http_get", side_effect=get):
            TS.refresh(old)                                      # meteen nog eens: niets
        self.assertEqual(len([u for u in self.calls[n:] if "ivanstanojevic" in u or "celestrak" in u]), 0)


if __name__ == "__main__":
    unittest.main()


class MigrateNamesTests(unittest.TestCase):
    def test_tle_without_norad_number(self):
        """One TLE in the cache whose number cannot be read must not break the satellite manager."""
        from modules.tle_sources import migrate_names
        new = {"x": [["ISS", "1 25544U 98067A", "2 25544"], ["BROKEN", "1 ?????", "2 ?????"]]}
        self.assertEqual(migrate_names(["ISS (ZARYA)", "UNKNOWN"], new, None), ["ISS", "UNKNOWN"])
