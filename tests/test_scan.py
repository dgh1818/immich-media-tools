import errno
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


with patch.dict(os.environ, {'CID_MEDIA_ROOT': str(Path(__file__).resolve().parent)}):
    import app


class ScanTest(unittest.TestCase):
    def test_reports_unreadable_directories_and_keeps_found_pairs(self):
        root = Path(__file__).resolve().parent

        def walk(base, *, followlinks, onerror):
            yield str(base), ['denied'], ['vivo_20251230_195613_102.jpg', 'vivo_20251230_195613_102.mp4']
            onerror(PermissionError(errno.EACCES, 'Permission denied', str(root / 'denied')))

        with patch.object(app, 'ROOT', root), patch.object(app.os, 'walk', side_effect=walk):
            result = app.scan('.')

        self.assertEqual(result['unreadable'], ['denied'])
        self.assertEqual(result['pairs'], [{
            'image': 'vivo_20251230_195613_102.jpg',
            'video': 'vivo_20251230_195613_102.mp4',
            'hasSidecar': False,
        }])

    def test_directory_scope_discovers_and_reuses_mapping(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / 'travel'
            folder.mkdir()
            (folder / 'photo.jpg').write_bytes(b'photo')
            client = SimpleNamespace(directory_roots={}, detect_root_from_asset=lambda path, kind: '/photos')
            with patch.object(app, 'ROOT', root):
                self.assertEqual(app.detect_directory_root(client, folder), '/photos')
                client.detect_root_from_asset = lambda path, kind: self.fail('should use cached mapping')
                self.assertEqual(app.detect_directory_root(client, folder), '/photos')


if __name__ == '__main__':
    unittest.main()
