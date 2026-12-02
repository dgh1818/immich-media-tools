import io
import json
import os
import unittest
from unittest.mock import patch

import geocode


class GeocodeTest(unittest.TestCase):
    def test_reverse_geocode_uses_header_and_maps_china_municipality(self):
        class Opener:
            def open(self, request, timeout):
                self.request = request
                self.timeout = timeout
                return io.BytesIO(json.dumps({'returnCode': '0', 'sites': [{
                    'address': {'country': '中国', 'adminArea': '上海市', 'city': '上海市',
                                'tertiaryAdminArea': '黄浦区'},
                    'formatAddress': '上海市黄浦区',
                }]}).encode())

        opener = Opener()
        with patch('geocode.build_opener', return_value=opener):
            result = geocode.reverse_geocode('test-key', 31.2, 121.4)
        self.assertEqual((result['country'], result['state'], result['city']), ('中国', '上海市', '黄浦区'))
        self.assertEqual(opener.request.get_header('Authorization'), 'Bearer test-key')
        self.assertNotIn('test-key', opener.request.full_url)
        self.assertEqual(json.loads(opener.request.data)['location'], {'lat': 31.2, 'lng': 121.4})

    def test_provider_error_does_not_produce_a_location(self):
        class Opener:
            def open(self, request, timeout):
                return io.BytesIO(b'{"returnCode":"401","sites":[]}')

        with patch('geocode.build_opener', return_value=Opener()):
            with self.assertRaisesRegex(ValueError, '401'):
                geocode.reverse_geocode('test-key', 31.2, 121.4)

    def test_compose_password_is_not_sent_to_a_different_host(self):
        config = {'CID_DB_HOST': 'database', 'CID_DB_PORT': '5432', 'CID_DB_USER': 'postgres',
                  'CID_DB_NAME': 'immich', 'CID_DB_PASSWORD': 'private'}
        with patch.dict(os.environ, config, clear=True):
            self.assertEqual(geocode.database_config({})['password'], 'private')
            with self.assertRaises(ValueError):
                geocode.database_config({'host': 'other-server'})
            self.assertEqual(geocode.database_config({'host': 'other-server', 'password': 'other'})['password'], 'other')


if __name__ == '__main__':
    unittest.main()
