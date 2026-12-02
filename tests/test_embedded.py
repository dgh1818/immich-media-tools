import os
import struct
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from embedded import embed_pair


def box(name, data=b''):
    return struct.pack('>I4s', 8 + len(data), name) + data


class EmbeddedTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.image = Path(self.directory.name) / 'test.jpg'
        self.video = Path(self.directory.name) / 'test.mp4'
        self.photo_bytes = b'\xff\xd8\xff\xe0\x00\x04AB\xff\xda\x00\x02xyz\xff\xd9'
        self.video_bytes = box(b'ftyp', b'test') + box(b'moov') + box(b'mdat', b'video')
        self.image.write_bytes(self.photo_bytes)
        self.video.write_bytes(self.video_bytes)
        for item in (self.image, self.video):
            os.utime(item, ns=(1_700_000_000_123_456_789, 1_700_000_000_987_654_321))

    def tearDown(self):
        self.directory.cleanup()

    def test_embedded_data_preserves_media_and_modification_times(self):
        before = [item.stat().st_mtime_ns for item in (self.image, self.video)]
        embed_pair(self.image, self.video, uuid.uuid4())
        image = self.image.read_bytes()
        added = len(image) - len(self.photo_bytes)
        self.assertEqual(image[:8] + image[8 + added:], self.photo_bytes)
        self.assertTrue(self.video.read_bytes().startswith(self.video_bytes))
        self.assertEqual([item.stat().st_mtime_ns for item in (self.image, self.video)], before)

    def test_video_rolls_back_if_photo_replace_fails(self):
        mtime = self.video.stat().st_mtime_ns
        with patch('embedded.os.replace', side_effect=OSError('test failure')):
            with self.assertRaises(OSError):
                embed_pair(self.image, self.video, uuid.uuid4())
        self.assertEqual(self.image.read_bytes(), self.photo_bytes)
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertEqual(self.video.stat().st_mtime_ns, mtime)


if __name__ == '__main__':
    unittest.main()
