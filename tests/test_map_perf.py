"""Kaart: vector-kustlijnen, instelbare DX-lijnen, momentopname bij pannen, kleinere lagen."""

import os
import struct
import sys
import tempfile
import unittest

_KEEP: list = []          # kaarten leven door tot het einde (zoals in het programma)

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _shp_polygon(rings: list[list[tuple[float, float]]]) -> bytes:
    """Minimale .shp met één polygoon-record (voor de inleestest)."""
    pts = [p for r in rings for p in r]
    parts, i = [], 0
    for r in rings:
        parts.append(i)
        i += len(r)
    content = struct.pack("<i4d2i", 5, 0, 0, 0, 0, len(rings), len(pts))
    content += struct.pack(f"<{len(parts)}i", *parts)
    content += struct.pack(f"<{2 * len(pts)}d", *[c for p in pts for c in p])
    rec = struct.pack(">2i", 1, len(content) // 2) + content
    header = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, (100 + len(rec)) // 2) + struct.pack("<2i", 1000, 5) + bytes(64)
    return header + rec


class CoastTests(unittest.TestCase):

    def test_parse_and_scene_coordinates(self):
        import hud.coast as C
        from modules.mapview import MAP_W, MAP_H
        data = _shp_polygon([[(5.0, 53.0), (5.5, 53.0), (5.5, 53.4), (5.0, 53.0)],
                             [(179.0, -8.0), (179.1, -8.0), (179.1, -8.1), (179.0, -8.0)]])
        rings = C.parse_shp(data)
        self.assertEqual(len(rings), 2)
        xy = C.to_scene(rings[0])
        self.assertAlmostEqual(float(xy[0, 0]), (5.0 + 180) / 360 * MAP_W, places=2)
        self.assertAlmostEqual(float(xy[0, 1]), (90 - 53.0) / 180 * MAP_H, places=2)

    def test_simplify_keeps_shape_and_minimum(self):
        import hud.coast as C
        ring = np.array([[0, 0], [0.01, 0], [0.02, 0], [5, 0], [5, 5], [0, 5], [0, 0]], dtype=np.float32)
        s = C.simplify(ring, 1.0)
        self.assertLess(len(s), len(ring))
        self.assertGreaterEqual(len(s), 3)

    def test_cache_round_trip_and_small_islands_as_dots(self):
        _app()
        import zipfile, io
        import hud.coast as C
        from PySide6.QtGui import QImage, QPainter, QTransform
        from PySide6.QtWidgets import QStyleOptionGraphicsItem
        big = [(0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0), (0.0, 0.0)]
        tiny = [(100.0, -10.0), (100.01, -10.0), (100.01, -10.01), (100.0, -10.0)]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("x.shp", _shp_polygon([big, tiny]))
        path = os.path.join(tempfile.mkdtemp(), "coast.npz")
        C.build_cache({"land": buf.getvalue()}, path)
        rings = C.load_cache(path)
        self.assertEqual(len(rings), 2)
        layer = C.CoastLayer()
        data = C.Rings(rings)
        data.prepare(0)
        layer.set_data(data)
        img = QImage(400, 200, QImage.Format.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        p.setWorldTransform(QTransform.fromScale(0.1, 0.1))      # hele wereld
        opt = QStyleOptionGraphicsItem()
        opt.exposedRect = layer.boundingRect()                    # hele kaart in beeld
        layer.paint(p, opt)
        layer.lines.paint(p, opt)                                 # lijnen en stipjes (boven de nacht)
        p.end()
        # het kleine eiland is als stip getekend: er staat iets op zijn plek
        from modules.mapview import MAP_W, MAP_H
        x = int((100.005 + 180) / 360 * MAP_W * 0.1)
        y = int((90 + 10.005) / 180 * MAP_H * 0.1)
        alphas = [img.pixelColor(x + dx, y + dy).alpha() for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        self.assertGreater(max(alphas), 0)


class MapViewTests(unittest.TestCase):

    def test_dx_lines_cosmetic_and_modes(self):
        _app()
        from modules.layers import DXSpotsLayer
        layer = DXSpotsLayer()
        layer.set_line_style(1.5, 0.5, False, "all", 15)
        g = layer._build_geom([(52, 5, "PA1", 14074.0, 40, -74, 3), (35, 139, "JA1", 14074.0, 40, -74, 60)])
        lines = sum(len(x["lines"]) for x in g)
        self.assertEqual(lines, 2)
        pen = g[0]["dash"]
        self.assertTrue(pen.isCosmetic())                         # niet dikker bij inzoomen
        self.assertAlmostEqual(pen.widthF(), 1.5)
        self.assertEqual(pen.color().alpha(), 127)
        layer.set_line_style(1.5, 0.5, False, "recent", 15)
        g = layer._build_geom([(52, 5, "PA1", 14074.0, 40, -74, 3), (35, 139, "JA1", 14074.0, 40, -74, 60)])
        self.assertEqual(sum(len(x["lines"]) for x in g), 1)       # alleen de verse spot
        layer.set_line_style(1.5, 0.5, False, "none", 15)
        g = layer._build_geom([(52, 5, "PA1", 14074.0, 40, -74, 3)])
        self.assertEqual(sum(len(x["lines"]) for x in g), 0)
        self.assertEqual(sum(len(x["dx"]) for x in g), 1)          # stip blijft
        self.assertFalse(layer._anim_timer.isActive())             # animatie standaard uit

    def test_snapshot_during_interaction(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        app = _app()
        from hud.map_canvas import StyledMapView
        m = StyledMapView()
        m.resize(500, 260)
        m.show()
        app.processEvents()
        m._begin_interaction()
        self.assertTrue(m._snap_live)
        self.assertIsNotNone(m._snap)
        m.viewport().repaint()                                      # tekent de momentopname, geen fout
        m._end_interaction()
        self.assertFalse(m._snap_live)
        m.hide()
        _KEEP.append(m)        # niet opruimen tijdens de testrun: eigen threads/timers kunnen nog lopen

    def test_wheel_zooms_around_mouse_and_layers_keep_size(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        app = _app()
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QWheelEvent
        from hud.map_canvas import StyledMapView
        from modules import layers as L
        m = StyledMapView()
        m.resize(800, 400)
        m.show()
        app.processEvents()
        _KEEP.append(m)
        k_fit = L.zoom_k(m._dx_spots)
        self.assertAlmostEqual(k_fit, 1.0, places=3)                 # hele kaart: zoals voorheen
        pos = QPointF(600, 120)                                       # niet het midden
        before = m.mapToScene(pos.toPoint())
        for _ in range(4):
            ev = QWheelEvent(pos, m.viewport().mapToGlobal(pos.toPoint()), QPoint(0, 0), QPoint(0, 120),
                             Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                             Qt.ScrollPhase.NoScrollPhase, False)
            m.wheelEvent(ev)
        after = m.mapToScene(pos.toPoint())
        zoom = m.transform().m11() / m._fit_scale()
        self.assertGreater(zoom, 1.5)
        self.assertLess(abs(after.x() - before.x()), 3)               # punt onder de muis blijft
        self.assertLess(abs(after.y() - before.y()), 3)
        self.assertAlmostEqual(L.zoom_k(m._dx_spots), 1 / zoom, places=3)   # stippen/letters vast
        m.hide()

    def test_overlays_half_size(self):
        from modules import mapview as MV
        self.assertEqual((MV.OVERLAY_W, MV.OVERLAY_H), (MV.MAP_W // 2, MV.MAP_H // 2))
        _app()
        night, gray = MV.render_night_gray(10.0, 20.0)
        self.assertEqual((night.width(), night.height()), (MV.OVERLAY_W, MV.OVERLAY_H))


if __name__ == "__main__":
    unittest.main()
