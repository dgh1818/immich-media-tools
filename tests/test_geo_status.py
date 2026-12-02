import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request, urlopen

with patch.dict(os.environ, {'CID_MEDIA_ROOT': str(Path(__file__).resolve().parent)}):
    import app


class GeoStatusTest(unittest.TestCase):
    def test_status_checks_database_and_retains_configuration_on_failure(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(app, 'GEO_KEY_FILE', Path(directory) / '.env'):
            cookie = app.new_session().split(';', 1)[0]
            token = cookie.split('=', 1)[1]
            client = SimpleNamespace(user_id='user', email='test@example.test')
            app.IMMICH_CONNECTIONS[token] = client
            app.GEO_CONNECTIONS[token] = {'host': 'database'}
            server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'

            def status():
                request = Request(base + '/api/geo/status', b'{}', method='POST', headers={
                    'Content-Type': 'application/json', 'Origin': base, 'Cookie': cookie,
                })
                with urlopen(request, timeout=5) as response:
                    return json.load(response)

            try:
                with patch.object(app, 'verify_database') as verify:
                    self.assertTrue(status()['connected'])
                    verify.assert_called_once_with({'host': 'database'}, client.user_id, client.email)
                with patch.object(app, 'verify_database', side_effect=ValueError('offline')):
                    result = status()
                self.assertFalse(result['connected'])
                self.assertTrue(result['configured'])
                self.assertIn(token, app.GEO_CONNECTIONS)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
                app.SESSIONS.pop(token, None)
                app.IMMICH_CONNECTIONS.pop(token, None)
                app.GEO_CONNECTIONS.pop(token, None)


if __name__ == '__main__':
    unittest.main()
