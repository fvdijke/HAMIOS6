"""Country borders layer (hud/borders.py): shapefile parsing, cache, drawing, and the layer lists."""

import io
import os
import struct
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _shp(lines):
    """A minimal .shp with polyline records (type 3)."""
    recs = b""
    for n, pts in enumerate(lines, 1):
        body = struct.pack("<i4d2i", 3, 0, 0, 0, 0, 1, len(pts)) + struct.pack("<i", 0)
        body += b"".join(struct.pack("<2d", x, y) for x, y in pts)
        recs += struct.pack(">2i", n, len(body) // 2) + body
    return b"\0" * 100 + recs


class BorderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_parse_cache_and_draw(self):
        from PySide6.QtGui import QImage, QPainter, QColor
        from PySide6.QtWidgets import QStyleOptionGraphicsItem
        from hud import borders as B
        lines = [[(5.0, 50.0), (6.0, 51.0), (7.0, 51.5)], [(-10.0, 0.0), (10.0, 0.0)]]
        parsed = B.parse_lines(_shp(lines))
        self.assertEqual([len(p) for p in parsed], [3, 2])
        self.assertAlmostEqual(parsed[0][1][1], 51.0)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("ne.shp", _shp(lines))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "b.npz")
            B.build_cache(buf.getvalue(), p)
            got = B.load_cache(p)
        self.assertEqual(len(got), 2)
        data = B.Lines(got)
        self.assertEqual(data.poly(3, 0).count(), 3)
        layer = B.BorderLayer()
        layer.set_data(data)
        self.assertTrue(layer.loaded)
        img = QImage(400, 200, QImage.Format.Format_ARGB32)
        img.fill(QColor(0, 0, 0))
        pa = QPainter(img)
        pa.scale(400 / 4096, 200 / 2048)
        opt = QStyleOptionGraphicsItem()
        opt.exposedRect = layer.boundingRect()
        layer.paint(pa, opt)
        pa.end()
        # the equator line from -10 to +10 degrees is drawn in the middle of the picture
        self.assertGreater(QColor(img.pixel(200, 100)).lightness(), 40)
        self.assertEqual(QColor(img.pixel(50, 30)).lightness(), 0)

    def test_layer_lists(self):
        from hud import digi_map, map_page
        from hud.strings import t
        self.assertIn("borders", digi_map.LAYERS)
        self.assertLess(digi_map.LAYERS.index("coast"), digi_map.LAYERS.index("night"))   # map before sky
        self.assertLess(digi_map.LAYERS.index("night"), digi_map.LAYERS.index("paths"))   # sky before stations
        groups = {g: [a for a, _k in items] for g, items in map_page.LAYER_GROUPS}
        attrs = [a for items in groups.values() for a in items]
        self.assertEqual(len(attrs), len(set(attrs)))
        for group, attr in (("weather", "show_clouds"), ("map", "show_coast"), ("map", "show_borders"),
                            ("sky", "show_night"), ("iono", "show_aurora"), ("space", "show_msk")):
            self.assertIn(attr, groups[group])
            self.assertNotEqual(t(f"layers.cat.{group}"), f"layers.cat.{group}")
        self.assertNotEqual(t("ov.borders"), "ov.borders")
        self.assertNotEqual(t("digimap.layer.borders"), "digimap.layer.borders")
