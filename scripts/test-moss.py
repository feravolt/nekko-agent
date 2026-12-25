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
                     mock.patch.object(moss, 'finish', side_effect=lambda image, _: (image, {})):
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
