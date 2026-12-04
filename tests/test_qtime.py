"""6.0.14: alle tijden in QTH-tijd (met of zonder zomertijd), of in UTC."""

import datetime as dt
import os
import sys
import unittest
import zoneinfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import qtime as QT       # noqa: E402

UTC = dt.timezone.utc
SUMMER = dt.datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
WINTER = dt.datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


class QTimeTests(unittest.TestCase):

    def setUp(self):
        self._old = dict(QT._state)
        self._zones = dict(QT._zone_cache)
        # QTH in Nederland (Europe/Amsterdam), zonder de tijdzonecache op schijf
        QT._zone_cache[(52.0, 5.0)] = zoneinfo.ZoneInfo("Europe/Amsterdam")
        QT.configure(52.0, 5.0, utc=False, dst=True)

    def tearDown(self):
        QT._state.update(self._old)
        QT._zone_cache.clear()
        QT._zone_cache.update(self._zones)

    def test_qth_time_with_dst(self):
        self.assertEqual(QT.hm(SUMMER), "14:00")            # CEST = UTC+2
        self.assertEqual(QT.zone_label(SUMMER), "CEST")
        self.assertEqual(QT.hm(WINTER), "13:00")            # CET = UTC+1
        self.assertEqual(QT.zone_label(WINTER), "CET")

    def test_qth_time_without_dst(self):
        QT.configure(dst=False)
        self.assertEqual(QT.hm(SUMMER), "13:00")            # hele jaar standaardtijd
        self.assertEqual(QT.zone_label(SUMMER), "CET")
        self.assertEqual(QT.hm(WINTER), "13:00")

    def test_utc(self):
        QT.configure(utc=True)
        self.assertEqual(QT.hm(SUMMER), "12:00")
        self.assertEqual(QT.zone_label(SUMMER), "UTC")
        self.assertEqual(QT.zone_label(SUMMER, qth=True), "CEST")   # klok bovenbalk: QTH blijft
        self.assertEqual(QT.qth_time(SUMMER).hour, 14)

    def test_qth_zone_not_pc_zone(self):
        QT._zone_cache[(35.68, 139.69)] = zoneinfo.ZoneInfo("Asia/Tokyo")
        QT.configure(35.68, 139.69)
        self.assertEqual(QT.hm(WINTER), "21:00")            # JST = UTC+9, ook op een Nederlandse pc
        self.assertEqual(QT.zone_label(WINTER), "JST")

    def test_zone_without_abbreviation(self):
        QT._zone_cache[(25.0, 55.0)] = zoneinfo.ZoneInfo("Asia/Dubai")
        QT.configure(25.0, 55.0)
        self.assertEqual(QT.zone_label(WINTER), "UTC+4")

    def test_spot_and_schedule_times_from_utc(self):
        self.assertEqual(QT.from_utc_hhmm("12:35", SUMMER), "14:35")
        self.assertEqual(QT.from_utc_hhmm("1235", WINTER), "13:35")
        self.assertEqual(QT.from_utc_hhmm("—"), "—")                   # onleesbaar: ongewijzigd
        self.assertEqual(QT.from_utc_range("0600-0800", WINTER), "07:00–09:00")
        QT.configure(utc=True)
        self.assertEqual(QT.from_utc_range("0600-0800", WINTER), "06:00–08:00")

    def test_naive_times_are_pc_time(self):
        naive = dt.datetime(2026, 1, 15, 12, 0)                        # datetime.now() zonder zone
        self.assertEqual(QT.local(naive), naive.astimezone().astimezone(QT.local(WINTER).tzinfo))


if __name__ == "__main__":
    unittest.main()
