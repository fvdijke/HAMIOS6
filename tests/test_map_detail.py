"""Scherpere kaart bij inzoomen: detailniveaus, tegelrekenwerk, banden maken, laag."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class DetailMathTests(unittest.TestCase):

    def test_level_for_zoom(self):
        from hud.map_detail import level_for
        self.assertEqual(level_for(0.5), 0)          # hele wereld: basiskaart
        self.assertEqual(level_for(1.3), 0)
        self.assertEqual(level_for(2.0), 1)
        self.assertEqual(level_for(8.0), 2)

    def test_tiles_cover_rect(self):
        from PySide6.QtCore import QRectF
        from hud.map_detail import TILE, tile_rect, tiles_in
        from modules.mapview import MAP_W, MAP_H
        self.assertEqual(len(tiles_in(QRectF(0, 0, MAP_W, MAP_H), 1)), (8192 // TILE) * (4096 // TILE))
        tiles = tiles_in(QRectF(1000, 500, 10, 10), 2)
        self.assertEqual(len(tiles), 1)
        self.assertTrue(tile_rect(2, *tiles[0]).contains(QRectF(1000, 500, 10, 10)))
        self.assertEqual(tile_rect(1, 1, 0).width(), TILE * MAP_W / 8192)

    def test_render_band_from_source(self):
        _app()
        from PySide6.QtGui import QColor, QImage
        import hud.map_detail as MD
        d = tempfile.mkdtemp()
        src = QImage(400, 200, QImage.Format.Format_RGB32)
        src.fill(QColor(20, 40, 160))                    # zee
        for x in range(100, 200):
            for y in range(50, 150):
                src.setPixelColor(x, y, QColor(90, 110, 60))   # land
        src.save(os.path.join(d, "src_bluemarble.jpg"), "JPG", 95)
        with mock.patch.object(MD, "detail_dir", return_value=d):
            band = MD.render_band("classic", 120, 160, 800, 400)  # 2× zo groot; bronrijen 60–80 = door het land
        self.assertEqual((band.width(), band.height()), (800, 40))
        sea, land = band.pixelColor(20, 20), band.pixelColor(300, 30)
        self.assertEqual((sea.red(), sea.green(), sea.blue()), (27, 58, 92))     # classic-zee
        self.assertEqual((land.red(), land.green(), land.blue()), (45, 96, 128))  # classic-land


class DetailLayerTests(unittest.TestCase):

    def test_asks_for_tiles_only_when_zoomed_in(self):
        _app()
        from PySide6.QtGui import QImage, QPainter, QTransform
        from PySide6.QtWidgets import QStyleOptionGraphicsItem
        import hud.map_detail as MD
        with mock.patch.object(MD, "tiles_ready", return_value=False):
            view = mock.MagicMock()
            layer = MD.DetailLayer(view)
            asked = []
            layer.need_build = asked.append
            layer.set_style("satellite")
            img = QImage(100, 100, QImage.Format.Format_ARGB32)
            opt = QStyleOptionGraphicsItem()
            p = QPainter(img)
            p.setWorldTransform(QTransform.fromScale(0.4, 0.4))     # hele wereld
            layer.paint(p, opt)
            self.assertEqual(asked, [])
            p.setWorldTransform(QTransform.fromScale(4, 4))          # ver ingezoomd
            layer.paint(p, opt)
            layer.paint(p, opt)
            p.end()
            self.assertEqual(asked, ["satellite"])                   # één keer
            layer.set_enabled(False)
            layer.shutdown()


if __name__ == "__main__":
    unittest.main()
