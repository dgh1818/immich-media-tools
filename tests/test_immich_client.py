import unittest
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


if __name__ == '__main__':
    unittest.main()
