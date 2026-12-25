"""Run with the staged Atomic Python, without input photos or model weights."""
import base64
import io
import sys
from pathlib import Path
from unittest import TestCase, main, mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'target/release/diffusion'))
import moss
from moss import Image, np


class MossTests(TestCase):
    def test_region_uses_original_pixels_and_rejects_bad_boxes(self):
        source = Image.new('RGB', (200, 200), 'red')
        generated = Image.new('RGB', source.size, 'blue')
        for invalid in ([], '2', [-1, 0, 600, 610], [0, 900, 800, 100], [0, 0, 1000, 1000]):
            self.assertIsNone(moss.edit_region(source.size, invalid))
        result = moss.protect_frame(source, generated, {'box': [200, 200, 800, 800], 'faceEdit': True}, {})
        self.assertEqual(result.getpixel((100, 100)), (0, 0, 255))
        self.assertEqual(result.getpixel((10, 10)), (255, 0, 0))

    def test_local_colour_change_across_a_box_boundary(self):
        source = Image.new('RGB', (400, 400), 'red')
        rendered = source.copy()
        rendered.paste('blue', (180, 160, 278, 220))
        rendered.paste('blue', (300, 310, 400, 400))
        mask = moss.edit_region(source.size, [300, 300, 620, 620], source, rendered)
        self.assertGreater(mask.getpixel((266, 180)), 245)
        self.assertEqual(mask.getpixel((266, 60)), 0)
        self.assertEqual(mask.getpixel((311, 320)), 0)

    def test_yunet_numpy_coordinates_survive_mask_and_alignment(self):
        source = Image.new('RGB', (200, 200), 'red')
        rendered = Image.new('RGB', source.size, 'blue')
        faces = [(1., tuple(np.array([20, 20, 90, 98], np.float32)), np.array(moss.ARCFACE))]
        for anchored in (True, False):
            with mock.patch.object(moss, 'detect', return_value=faces), \
                 mock.patch.object(moss, 'Network'), mock.patch.object(moss, 'similarity', return_value=.98):
                stats = {}
                result = moss.keep_faces(source, rendered, stats, faces, anchored=anchored)
                self.assertEqual(stats['protectedFaces'], 1)
                self.assertEqual(result.getpixel((60, 65)), (255, 0, 0))
                self.assertEqual(result.getpixel((180, 195)), (0, 0, 255))

    def test_direct_backdrop_is_not_sampled_or_restored(self):
        source = Image.new('RGB', (160, 160), 'red')
        buf = io.BytesIO()
        source.save(buf, 'PNG')
        options = {'direct': True, 'refs': ['data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()]}
        mask = Image.new('L', source.size)
        mask.paste(255, (0, 0, 80, 160))
        with mock.patch.object(moss, 'portrait_alpha', return_value=mask), mock.patch.object(moss, 'tiled', side_effect=AssertionError):
            image, stats = moss.finish(Image.new('RGB', (80, 160), 'green'), False, options)
        self.assertTrue(stats['matte'])
        self.assertEqual(image.getpixel((50, 80)), (255, 0, 0))
        self.assertEqual(image.getpixel((100, 80)), (0, 128, 0))

    def test_phone_photo_orientation_and_private_metadata(self):
        source = Image.new('RGB', (28, 16))
        source.paste('white', (8, 2, 20, 6))
        for fmt in ('JPEG', 'PNG', 'WEBP'):
            with self.subTest(fmt=fmt):
                buf = io.BytesIO()
                exif = Image.Exif()
                exif[274] = 6
                exif[315] = 'metadata for this test'
                source.save(buf, fmt, exif=exif)
                with mock.patch.object(moss.sys, 'stdin', buffer=io.BytesIO(base64.b64encode(buf.getvalue()))), \
                     mock.patch.object(moss, 'finish', side_effect=lambda image, _, options=None: (image, {})):
                    result = moss.main()
                with Image.open(io.BytesIO(base64.b64decode(result['b64_json']))) as restored:
                    self.assertEqual(restored.size, (16, 28))
                    self.assertEqual(restored.format, 'PNG')
                    self.assertFalse(restored.getexif())

    def test_tile_cost_and_edges(self):
        for size in [(736, 1104), (1104, 736)]:
            self.assertEqual(moss.tile_shape(size, 1), (368, 64))
            self.assertEqual(moss.tile_shape(size, 4), (368, 32))
        for size in [(1, 17), (367, 1104), (512, 512)]:
            self.assertEqual(moss.tile_shape(size, 1), (192, 32))
        pixels = np.random.default_rng(7).integers(0, 255, (749, 742, 3), np.uint8)
        echo = lambda x: [x.transpose(2, 0, 1)[None]]
        result = moss.tiled(Image.fromarray(pixels), echo, 1, 368, 64)
        self.assertTrue(np.array_equal(pixels, np.asarray(result)))

    def test_size_and_nms(self):
        boxes = [(.81, (5, 5, 70, 70), None), (.99, (0, 0, 31, 31), None),
                 (.94, (60, 60, 80, 80), None), (.98, (64, 64, 80, 80), None),
                 (.96, (200, 60, 128, 128), None), (.88, (400, 60, 32, 32), None)]
        self.assertEqual([s for s, *_ in moss.select_faces(boxes, (640, 864))], [.98, .96])
        self.assertEqual([s for s, *_ in moss.select_faces(boxes, (1280, 1728))], [.98, .96])
        self.assertFalse(moss.select_faces(boxes[-1:], (736, 1104)))
        self.assertTrue(moss.select_faces([(.82, (0, 0, 40, 40), None)], (736, 1104)))

    def test_identity_gate_discards_rejected_blend(self):
        original = Image.new('RGB', (512, 512), (0, 0, 0))
        faces = [(1, None, moss.FFHQ)]
        network = lambda x: [np.ones((1, 3, 512, 512), np.float32)]
        for score, expected in ((.969999, 0), (.97, 51)):
            with mock.patch.object(moss, 'detect', return_value=faces), \
                 mock.patch.object(moss, 'Network', return_value=network), \
                 mock.patch.object(moss, 'similarity', return_value=score):
                stats = {}
                out = moss.restore_faces(original, stats)
                self.assertEqual(out.getpixel((256, 256))[0], expected)
                self.assertEqual(stats['accepted'], int(expected > 0))

    def test_one_pass_order_and_odd_tile_edges(self):
        image = Image.fromarray(np.random.default_rng(42).integers(0, 255, (31, 55, 3), np.uint8))
        events = []

        def network(path, stats):
            events.append(path)
            scale = 4 if path == moss.CLEAR else 1
            return lambda x: [x.repeat(scale, 0).repeat(scale, 1).transpose(2, 0, 1)[None]]

        for upscale in (False, True):
            events.clear()
            with mock.patch.object(moss, 'detect', side_effect=lambda *_: events.append(moss.YUNET) or []), \
                 mock.patch.object(moss, 'Network', side_effect=network):
                result, stats = moss.finish(image, upscale)
                self.assertEqual(events, [moss.YUNET, moss.GATER] + ([moss.CLEAR] if upscale else []))
                self.assertEqual(result.size, (220, 124) if upscale else image.size)
                self.assertEqual(stats['accepted'], 0)
            tiles = moss.tiled(image, network(moss.CLEAR, {}), 4, core=16, pad=4)
            self.assertTrue(np.array_equal(np.asarray(tiles), np.asarray(image).repeat(4, 0).repeat(4, 1)))


if __name__ == '__main__':
    main()
