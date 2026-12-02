import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from immich_client import ImmichClient


class FakeImmich(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        name = request['filter']['originalFileName']['eq']
        kind = 'IMAGE' if name.endswith('.jpg') else 'VIDEO'
        asset = {'id': kind, 'ownerId': 'owner', 'type': kind, 'libraryId': 'library',
                 'originalFileName': name, 'originalPath': '/photos/trip/' + name}
        self.send_body(json.dumps({'assets': {'items': [asset], 'nextCursor': None}}).encode())

    def do_GET(self):
        if self.headers.get('Authorization') != 'Bearer token':
            self.send_error(401)
            return
        self.send_body(b'photo' if '/IMAGE/' in self.path else b'video')

    def send_body(self, body):
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class MappingHttpTest(unittest.TestCase):
    def test_detects_mapping_through_http_without_manual_root(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), FakeImmich)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                folder = Path(directory) / 'trip'
                folder.mkdir()
                (folder / 'photo.jpg').write_bytes(b'photo')
                (folder / 'photo.mp4').write_bytes(b'video')
                before = [(folder / name).stat().st_mtime_ns for name in ('photo.jpg', 'photo.mp4')]
                client = ImmichClient('http://127.0.0.1:' + str(server.server_port), token='token',
                                      user_id='owner', media_root=directory)
                photo, video = client.resolve_pair('trip/photo.jpg', 'trip/photo.mp4')
                self.assertEqual((photo['id'], video['id'], client.root), ('IMAGE', 'VIDEO', '/photos'))
                self.assertEqual(before, [(folder / name).stat().st_mtime_ns for name in ('photo.jpg', 'photo.mp4')])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
