import os
import shutil
import struct
import tempfile
import threading
import unittest
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen

from embedded import fcntl, jpeg_insert_position
from legacy_live_photo import extract_legacy, inspect_legacy

with patch.dict(os.environ, {'CID_MEDIA_ROOT': str(Path(__file__).resolve().parent)}):
    import app


def box(kind, data=b''):
    return struct.pack('>I4s', len(data) + 8, kind) + data


def combined(photo, video, cine=None):
    extra = b'' if cine is None else cine + len(cine).to_bytes(4, 'big')
    size = len(video) + len(extra) + 20
    tag = lambda value: value.encode().ljust(20, b' ')
    return photo + video + extra + tag('v2_f14' + ('_c' if cine is not None else '')) + tag('0:500') + tag(f'LIVE_{size}')


@unittest.skipIf(fcntl is None, 'requires Linux directory locks')
class LegacyLivePhotoTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.original = Path(self.directory.name) / 'IMG_20210424_164425.jpg'
        self.photo = b'\xff\xd8\xff\xe0\x00\x04AB\xff\xda\x00\x02xyz\xff\xd9'
        self.video = box(b'ftyp', b'test') + box(b'moov') + box(b'mdat', b'video')
        self.original.write_bytes(combined(self.photo, self.video))
        os.utime(self.original, ns=(1_700_000_000_123_456_789, 1_700_000_000_987_654_321))

    def tearDown(self):
        self.directory.cleanup()

    def test_extracts_to_new_directory_without_changing_original(self):
        original, mtime = self.original.read_bytes(), self.original.stat().st_mtime_ns
        self.assertEqual(inspect_legacy(self.original), (len(self.photo), len(self.photo) + len(self.video)))
        photo, video, cid = extract_legacy(self.original)
        self.assertEqual(self.original.read_bytes(), original)
        self.assertEqual(self.original.stat().st_mtime_ns, mtime)
        self.assertEqual((photo.name, video.name), ('IMG_20210424_164425.jpg', 'IMG_20210424_164425.mp4'))
        self.assertEqual(photo.parent, video.parent)
        self.assertEqual(photo.stat().st_mtime_ns, mtime)
        self.assertEqual(video.stat().st_mtime_ns, mtime)
        self.assertIn(cid.encode(), photo.read_bytes())
        self.assertIn(cid.encode(), video.read_bytes())
        self.assertTrue(video.read_bytes().startswith(self.video))
        self.assertEqual(photo.read_bytes()[:8] + photo.read_bytes()[8 + len(photo.read_bytes()) - len(self.photo):], self.photo)

    def test_cinemagraph_tail_is_not_included_in_video(self):
        self.original.write_bytes(combined(self.photo, self.video, b'cinemagraph'))
        photo, video, _ = extract_legacy(self.original)
        self.assertTrue(video.read_bytes().startswith(self.video))
        self.assertNotIn(b'cinemagraph', video.read_bytes())

    def test_existing_output_is_never_overwritten(self):
        photo, video, _ = extract_legacy(self.original)
        before = photo.read_bytes(), video.read_bytes()
        with self.assertRaisesRegex(ValueError, '输出目录已存在'):
            extract_legacy(self.original)
        self.assertEqual((photo.read_bytes(), video.read_bytes()), before)

    def test_invalid_tail_and_name_are_rejected(self):
        self.original.write_bytes(self.photo + self.video + b'LIVE_20')
        self.assertIsNone(inspect_legacy(self.original))
        with self.assertRaisesRegex(ValueError, '没有找到支持的'):
            extract_legacy(self.original)
        bad = self.original.with_name('ordinary.jpg')
        bad.write_bytes(combined(self.photo, self.video))
        with self.assertRaisesRegex(ValueError, '文件名应为'):
            extract_legacy(bad)

    @unittest.skipUnless(os.environ.get('CID_TEST_LEGACY'), '需要旧版华为合体照片样本')
    def test_real_combined_photo_and_video_are_preserved(self):
        shutil.copy2(os.environ['CID_TEST_LEGACY'], self.original)
        original = self.original.read_bytes()
        start, end = inspect_legacy(self.original)
        with self.original.open('rb') as source:
            insert = jpeg_insert_position(source)
        photo, video, cid = extract_legacy(self.original)
        output_photo, output_video = photo.read_bytes(), video.read_bytes()
        inserted = len(output_photo) - start
        self.assertEqual(output_photo[:insert] + output_photo[insert + inserted:], original[:start])
        self.assertEqual(output_video[:end - start], original[start:end])
        self.assertEqual(self.original.read_bytes(), original)
        self.assertIn(cid.encode(), output_photo)
        self.assertIn(cid.encode(), output_video)


class LegacyLivePhotoHttpTest(unittest.TestCase):
    def test_scan_and_video_range_preview(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(app, 'ROOT', Path(directory)):
            name = 'IMG_20210424_164425.jpg'
            photo = b'\xff\xd8\xff\xe0\x00\x04AB\xff\xda\x00\x02xyz\xff\xd9'
            video = box(b'ftyp', b'test') + box(b'moov') + box(b'mdat', b'video')
            (Path(directory) / name).write_bytes(combined(photo, video))
            cookie = app.new_session().split(';', 1)[0]
            token = cookie.split('=', 1)[1]
            server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                request = Request(base + '/api/legacy/scan', b'{"directory":"."}', method='POST', headers={
                    'Content-Type': 'application/json', 'Origin': base, 'Cookie': cookie,
                })
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(json.load(response)['items'], [{'image': name}])
                request = Request(base + '/legacy-video?path=' + name, headers={'Cookie': cookie, 'Range': 'bytes=4-11'})
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(response.status, 206)
                    self.assertEqual(response.headers['Content-Range'], f'bytes 4-11/{len(video)}')
                    self.assertEqual(response.read(), video[4:12])
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
                app.SESSIONS.pop(token, None)


if __name__ == '__main__':
    unittest.main()
