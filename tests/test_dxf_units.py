"""DXF units: a drawing is read in the unit its header ($INSUNITS) gives, and scaled to the
processor's units on load. Before, every number was taken as inches, so a metric export
(Onshape or Fusion in mm) came out 25.4x too big."""

import io
import contextlib
import os
import tempfile
import unittest

import ezdxf

from dxf_geometry import read_dxf
from frc_cam_postprocessor import FRCPostProcessor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def plate(units, w, h, hole_d):
    """A w x h rectangle with a round hole in the middle, in the given $INSUNITS; a path."""
    doc = ezdxf.new('R2010', units=units)
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h)], close=True)
    msp.add_circle((w / 2, h / 2), hole_d / 2)
    f = tempfile.NamedTemporaryFile(suffix='.dxf', delete=False)
    f.close()
    doc.saveas(f.name)
    return f.name


def load(path, units='inch'):
    pp = FRCPostProcessor(material_thickness=0.25, tool_diameter=0.157, units=units)
    with contextlib.redirect_stdout(io.StringIO()):
        pp.load_dxf(path)
        pp.identify_perimeter_and_pockets()
    xs = [p[0] for p in pp.perimeter]
    ys = [p[1] for p in pp.perimeter]
    return max(xs) - min(xs), max(ys) - min(ys), pp.circles[0]['diameter']


class TestDxfUnits(unittest.TestCase):

    def setUp(self):
        self.paths = []

    def tearDown(self):
        for p in self.paths:
            os.remove(p)

    def make(self, *args):
        self.paths.append(plate(*args))
        return self.paths[-1]

    def test_mm_drawing_in_inches(self):
        w, h, d = load(self.make(4, 101.6, 50.8, 12.7))   # $INSUNITS 4: mm
        self.assertAlmostEqual(w, 4.0, places=6)
        self.assertAlmostEqual(h, 2.0, places=6)
        self.assertAlmostEqual(d, 0.5, places=6)

    def test_cm_and_m(self):
        self.assertAlmostEqual(load(self.make(5, 10.16, 5.08, 1.27))[0], 4.0, places=6)
        self.assertAlmostEqual(load(self.make(6, 0.1016, 0.0508, 0.0127))[0], 4.0, places=6)

    def test_inch_drawing_unchanged(self):
        self.assertEqual(load(self.make(1, 4.0, 2.0, 0.5)), (4.0, 2.0, 0.5))

    def test_unitless_read_as_before(self):
        self.assertEqual(load(self.make(0, 4.0, 2.0, 0.5)), (4.0, 2.0, 0.5))

    def test_mm_processor(self):
        # the CLI's --units mm: an inch drawing comes out in mm, a mm one as it is
        w, _, d = load(self.make(1, 4.0, 2.0, 0.5), units='mm')
        self.assertAlmostEqual(w, 101.6, places=6)
        self.assertAlmostEqual(d, 12.7, places=6)
        self.assertAlmostEqual(load(self.make(4, 101.6, 50.8, 12.7), units='mm')[0], 101.6, places=6)

    def test_header_after_scaling(self):
        doc = read_dxf(self.make(4, 101.6, 50.8, 12.7))
        self.assertEqual(doc.header['$INSUNITS'], 1)

    def test_sample_metric_export(self):
        # test_part.dxf is a metric Onshape export ($INSUNITS 4), 50.8 x 201.651 mm
        w, h, _ = load(os.path.join(ROOT, 'test_part.dxf'))
        self.assertAlmostEqual(w, 50.8 / 25.4, places=3)
        self.assertAlmostEqual(h, 201.651 / 25.4, places=3)

    def test_part_outline_route(self):
        from frc_cam_gui_app import app, _compute_dxf_outline
        with app.test_request_context(), contextlib.redirect_stdout(io.StringIO()):
            geo = _compute_dxf_outline(self.make(4, 101.6, 50.8, 12.7))
        self.assertAlmostEqual(geo['width'], 4.0, places=3)
        self.assertAlmostEqual(geo['height'], 2.0, places=3)

    def test_tube_dims(self):
        from frc_cam_gui_app import _detect_tube_dims
        w, length = _detect_tube_dims(self.make(4, 25.4, 254.0, 5.0), 0)
        self.assertAlmostEqual(w, 1.0, places=6)
        self.assertAlmostEqual(length, 10.0, places=6)


if __name__ == '__main__':
    unittest.main()
