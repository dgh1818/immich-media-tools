import json
import io
import hashlib
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import embedded

with patch.dict(os.environ, {'CID_MEDIA_ROOT': str(Path(__file__).resolve().parent)}):
    import app


class HeifDispatchTest(unittest.TestCase):
    def test_video_fingerprint_accepts_short_reads(self):
        class ShortRead(io.BytesIO):
            def read(self, size=-1):
                return super().read(min(size, 4096))

        data = b'a' * 70000 + b'b' * 70000
        expected = hashlib.sha256(data[:65536] + data[-65536:]).hexdigest()
        self.assertEqual(embedded.video_fingerprint(ShortRead(data), len(data)), expected)
        with self.assertRaisesRegex(ValueError, '读取视频检查数据失败'):
            embedded.video_fingerprint(ShortRead(data), len(data) + 1)

    def test_heif_can_keep_image_xmp_but_not_video_xmp(self):
        image, video, cid = Path('photo.heic'), Path('photo.mp4'), uuid.uuid4()
        with patch.object(app, 'existing_sidecars', return_value=[]), \
                patch.object(app, 'metadata', return_value=[{'XMP:XMP': 'existing'}, {}]), \
                patch.object(app, 'embed_pair', return_value=str(cid)) as write:
            self.assertEqual(app._write_pair(image, video, cid, 'embedded', []), str(cid))
            write.assert_called_once()
        with patch.object(app, 'existing_sidecars', return_value=[]), \
                patch.object(app, 'metadata', return_value=[{}, {'XMP:XMP': 'existing'}]):
            with self.assertRaisesRegex(ValueError, '包含 XMP'):
                app._write_pair(image, video, cid, 'embedded', [])

    def test_old_exiftool_is_rejected(self):
        embedded.check_heif_exiftool.cache_clear()
        with patch.object(embedded.subprocess, 'run', return_value=SimpleNamespace(stdout='13.48\n')):
            with self.assertRaisesRegex(ValueError, '13.49'):
                embedded.check_heif_exiftool('old-exiftool')
        embedded.check_heif_exiftool.cache_clear()


@unittest.skipUnless(embedded.fcntl and os.environ.get('CID_TEST_HEIC') and os.environ.get('CID_TEST_HEIF'),
                     '需要 Linux、ExifTool 和 HEIC/HEIF 测试图片')
class HeifIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.exiftool = os.environ.get('CID_EXIFTOOL', 'exiftool')
        self.video_bytes = (self.box(b'ftyp', b'isom\0\0\0\0isom') + self.box(b'moov')
                            + self.box(b'mdat', b'original video data'))

    def tearDown(self):
        self.directory.cleanup()

    @staticmethod
    def box(kind, data=b''):
        return struct.pack('>I4s', 8 + len(data), kind) + data

    def pair(self, extension, source):
        image = self.root / ('photo' + extension)
        video = self.root / 'photo.mp4'
        shutil.copyfile(source, image)
        video.write_bytes(self.video_bytes)
        for path in (image, video):
            os.utime(path, ns=(1_700_000_000_123_456_789, 1_700_000_000_987_654_321))
        return image, video

    def tags(self, path, *args):
        output = subprocess.run([self.exiftool, '-j', '-G1', '-a', '-s', *args, str(path)],
                                capture_output=True, text=True, encoding='utf-8', check=True).stdout
        return json.loads(output)[0]

    def test_real_heic_and_heif_keep_xmp_and_video_data(self):
        for extension, key in (('.heic', 'CID_TEST_HEIC'), ('.heif', 'CID_TEST_HEIF')):
            with self.subTest(extension=extension), tempfile.TemporaryDirectory() as tmp:
                self.root = Path(tmp)
                image, video = self.pair(extension, os.environ[key])
                before = self.tags(image, '-XMP:all')
                mtimes = (image.stat().st_mtime_ns, video.stat().st_mtime_ns)
                cid = str(uuid.uuid4())
                with patch.object(app, 'ROOT', self.root):
                    self.assertEqual(app.write_pair(image, video, cid, 'embedded'), cid)
                after = self.tags(image, '-XMP:all')
                for key, value in before.items():
                    if key not in ('SourceFile', 'XMP-x:XMPToolkit'):
                        self.assertEqual(after.get(key), value, key)
                for path in (image, video):
                    data = self.tags(path, '-ContentIdentifier')
                    self.assertIn(cid, data.values())
                self.assertTrue(video.read_bytes().startswith(self.video_bytes))
                self.assertEqual(video.stat().st_size - len(self.video_bytes), 285)
                self.assertEqual((image.stat().st_mtime_ns, video.stat().st_mtime_ns), mtimes)

    def test_heif_write_failure_does_not_change_either_file(self):
        image, video = self.pair('.heic', os.environ['CID_TEST_HEIC'])
        before = (image.read_bytes(), video.read_bytes(), image.stat().st_mtime_ns, video.stat().st_mtime_ns)
        with patch.object(embedded, 'write_heif', side_effect=ValueError('write failed')):
            with self.assertRaisesRegex(ValueError, 'write failed'):
                embedded.embed_pair(image, video, uuid.uuid4())
        self.assertEqual((image.read_bytes(), video.read_bytes(), image.stat().st_mtime_ns,
                          video.stat().st_mtime_ns), before)
        self.assertFalse(embedded.pending_pair(image, video))

    def test_heif_recovers_after_interrupted_video_append(self):
        from test_embedded import CRASH_SCRIPT

        image, video = self.pair('.heic', os.environ['CID_TEST_HEIC'])
        mtimes = (image.stat().st_mtime_ns, video.stat().st_mtime_ns)
        first, retry = uuid.uuid4(), uuid.uuid4()
        result = subprocess.run([sys.executable, '-c', CRASH_SCRIPT, 'partial_append', str(image), str(video),
                                 str(first)], capture_output=True, text=True)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)
        self.assertTrue(embedded.pending_pair(image, video))
        self.assertEqual(embedded.embed_pair(image, video, retry), str(retry))
        self.assertFalse(embedded.pending_pair(image, video))
        self.assertEqual((image.stat().st_mtime_ns, video.stat().st_mtime_ns), mtimes)
        self.assertTrue(video.read_bytes().startswith(self.video_bytes))
        for path in (image, video):
            self.assertIn(str(retry), self.tags(path, '-ContentIdentifier').values())


if __name__ == '__main__':
    unittest.main()
