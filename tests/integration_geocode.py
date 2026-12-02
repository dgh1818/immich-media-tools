"""Run against a disposable PostgreSQL database named cid_test_* only."""

import os
import json
import threading
import tempfile
import urllib.request
import uuid
from pathlib import Path
from unittest.mock import patch

import psycopg

from geocode import list_assets, update_asset, verify_database


config = {
    'host': os.environ['GEOTEST_HOST'],
    'port': int(os.getenv('GEOTEST_PORT', '5432')),
    'user': os.environ['GEOTEST_USER'],
    'password': os.environ['GEOTEST_PASSWORD'],
    'dbname': os.environ['GEOTEST_DATABASE'],
}
if not config['dbname'].startswith('cid_test_'):
    raise RuntimeError('Refusing to run against a non-test database')

owner, other, photo, unrelated = (str(uuid.uuid4()) for _ in range(4))
with psycopg.connect(**config) as conn:
    conn.execute('CREATE TABLE "user" (id uuid PRIMARY KEY, email text)')
    conn.execute('''CREATE TABLE asset (id uuid PRIMARY KEY, "ownerId" uuid, "originalFileName" text,
        "originalPath" text, "fileCreatedAt" timestamptz, "deletedAt" timestamptz, type text)''')
    conn.execute('''CREATE TABLE asset_exif ("assetId" uuid PRIMARY KEY, latitude float8, longitude float8,
        country text, state text, city text)''')
    conn.execute('INSERT INTO "user" VALUES (%s, %s), (%s, %s)', (owner, 'test@example.test', other, 'other@example.test'))
    for asset_id, user_id, path in [(photo, owner, '/photos/trip/test.jpg'), (unrelated, other, '/photos/trip/other.jpg')]:
        conn.execute('INSERT INTO asset VALUES (%s, %s, %s, %s, now(), NULL, %s)',
                     (asset_id, user_id, path.rsplit('/', 1)[-1], path, 'IMAGE'))
        conn.execute('INSERT INTO asset_exif VALUES (%s, 31.2, 121.4, %s, %s, %s)',
                     (asset_id, 'old-country', 'old-state', 'old-city'))

verify_database(config, owner, 'test@example.test')
items = list_assets(config, owner, directory='/photos/trip')['items']
assert len(items) == 1 and items[0]['id'] == photo
assert not list_assets(config, owner, directory='/photos/other')['items']
updated = update_asset(config, owner, items[0], {'country': '中国', 'state': '上海市', 'city': '黄浦区'})
assert updated == {'country': '中国', 'state': '上海市', 'city': '黄浦区'}
try:
    update_asset(config, owner, items[0], {'country': 'other', 'state': 'other', 'city': 'other'})
    raise AssertionError('Stale preview accepted')
except ValueError:
    pass
with psycopg.connect(**config) as conn:
    result = conn.execute('SELECT country, state, city FROM asset_exif WHERE "assetId" = %s', (unrelated,)).fetchone()
    assert result == ('old-country', 'old-state', 'old-city')

# Exercise the real HTTP handlers with a disposable DB, authenticated test session and fake Petal response.
import app
from http.server import ThreadingHTTPServer

test_state = tempfile.TemporaryDirectory()
app.STATE_DIR = Path(test_state.name)
app.GEO_KEY_FILE = app.STATE_DIR / '.env'

class Client:
    user_id = owner
    email = 'test@example.test'
    root = '/photos'

cookie = app.new_session().split(';', 1)[0]
token = cookie.split('=', 1)[1]
app.IMMICH_CONNECTIONS[token] = Client()
server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
base = 'http://127.0.0.1:' + str(server.server_port)

def post(path, payload):
    request = urllib.request.Request(base + path, json.dumps(payload).encode(), method='POST', headers={
        'Content-Type': 'application/json', 'Origin': base, 'Cookie': cookie,
    })
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)

try:
    post('/api/geo/connect', {'host': config['host'], 'port': config['port'], 'user': config['user'],
                              'database': config['dbname'], 'password': config['password']})
    rows = post('/api/geo/assets', {'scope': 'all'})['items']
    assert len(rows) == 1 and rows[0]['id'] == photo
    assert post('/api/geo/key', {'key': 'test-key'})['saved']
    assert app.read_geo_key() == 'test-key' and app.GEO_KEY_FILE.stat().st_mode & 0o777 == 0o600
    status = post('/api/geo/status', {})
    assert status['hasKey'] and 'test-key' not in json.dumps(status)
    with patch('app.reverse_geocode', return_value={'country': '中国', 'state': '浙江省', 'city': '杭州市'}):
        preview = post('/api/geo/preview', {'id': photo})
    assert preview['place']['city'] == '杭州市'
    result = post('/api/geo/apply', {'ids': [photo]})
    assert result['results'][0]['place']['city'] == '杭州市'
    with psycopg.connect(**config) as conn:
        result = conn.execute('SELECT city FROM asset_exif WHERE "assetId" = %s', (photo,)).fetchone()
        assert result == ('杭州市',)
finally:
    server.shutdown()
    server.server_close()
    test_state.cleanup()
print('PostgreSQL and HTTP integration passed: scope, preview, update, stale-preview rejection')
