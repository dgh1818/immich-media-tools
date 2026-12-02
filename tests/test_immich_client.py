import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from immich_client import ImmichClient


class ImmichClientTest(unittest.TestCase):
    def test_resolves_external_asset_using_immich_mount_path(self):
        client = ImmichClient('http://localhost:2283', '/photos', user_id='owner')
        item = {'originalPath': '/photos/trip/vivo.jpg', 'ownerId': 'owner', 'type': 'IMAGE', 'libraryId': 'library'}
        with patch.object(client, 'request', return_value={'assets': {'items': [item]}}) as request:
            self.assertEqual(client.find_asset('trip/vivo.jpg', 'IMAGE'), item)
        request.assert_called_once_with('/search/metadata', {
            'filter': {'originalPath': {'eq': '/photos/trip/vivo.jpg'}}, 'size': 10,
        })

    def test_missing_external_asset_reports_path_to_check(self):
        client = ImmichClient('http://localhost:2283', '/wrong', user_id='owner')
        with patch.object(client, 'request', return_value={'assets': {'items': []}}):
            with self.assertRaisesRegex(ValueError, '/wrong/trip/vivo.jpg'):
                client.find_asset('trip/vivo.jpg', 'IMAGE')

    def test_automatically_maps_pair_and_checks_both_files(self):
        with tempfile.TemporaryDirectory() as directory:
            media = Path(directory) / 'trip'
            media.mkdir()
            (media / 'vivo.jpg').write_bytes(b'photo')
            (media / 'vivo.mp4').write_bytes(b'video')
            client = ImmichClient('http://localhost:2283', user_id='owner', media_root=directory)
            photo = {'id': 'p', 'originalFileName': 'vivo.jpg', 'originalPath': '/photos/trip/vivo.jpg',
                     'ownerId': 'owner', 'type': 'IMAGE', 'libraryId': 'library'}
            video = {'id': 'v', 'originalFileName': 'vivo.mp4', 'originalPath': '/photos/trip/vivo.mp4',
                     'ownerId': 'owner', 'type': 'VIDEO', 'libraryId': 'library'}
            responses = [{'assets': {'items': [photo]}}, {'assets': {'items': [video]}}]
            with patch.object(client, 'request', side_effect=responses), \
                    patch.object(client.download_opener, 'open', side_effect=[io.BytesIO(b'photo'), io.BytesIO(b'video')]):
                self.assertEqual(client.resolve_pair('trip/vivo.jpg', 'trip/vivo.mp4'), (photo, video))
            self.assertEqual(client.root, '/photos')

    def test_automatic_mapping_rejects_different_content(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'vivo.jpg').write_bytes(b'local-photo')
            (Path(directory) / 'vivo.mp4').write_bytes(b'video')
            client = ImmichClient('http://localhost:2283', user_id='owner', media_root=directory)
            photo = {'id': 'p', 'originalFileName': 'vivo.jpg', 'originalPath': '/photos/vivo.jpg',
                     'ownerId': 'owner', 'type': 'IMAGE', 'libraryId': 'library'}
            video = {'id': 'v', 'originalFileName': 'vivo.mp4', 'originalPath': '/photos/vivo.mp4',
                     'ownerId': 'owner', 'type': 'VIDEO', 'libraryId': 'library'}
            with patch.object(client, 'request', side_effect=[{'assets': {'items': [photo]}}, {'assets': {'items': [video]}}]), \
                    patch.object(client.download_opener, 'open', return_value=io.BytesIO(b'different-photo')):
                with self.assertRaisesRegex(ValueError, '文件内容不一致'):
                    client.resolve_pair('vivo.jpg', 'vivo.mp4')
            self.assertIsNone(client.root)

    def test_automatic_mapping_rejects_ambiguous_pairs(self):
        client = ImmichClient('http://localhost:2283', user_id='owner')
        def asset(root, suffix, kind):
            return {'id': root + suffix, 'originalFileName': 'vivo.' + suffix, 'originalPath': root + '/vivo.' + suffix,
                    'ownerId': 'owner', 'type': kind, 'libraryId': root}
        photos = [asset('/a', 'jpg', 'IMAGE'), asset('/b', 'jpg', 'IMAGE')]
        videos = [asset('/a', 'mp4', 'VIDEO'), asset('/b', 'mp4', 'VIDEO')]
        with patch.object(client, 'request', side_effect=[{'assets': {'items': photos}}, {'assets': {'items': videos}}]):
            with self.assertRaisesRegex(ValueError, '无法唯一识别'):
                client.resolve_pair('vivo.jpg', 'vivo.mp4')
        self.assertIsNone(client.root)


if __name__ == '__main__':
    unittest.main()
