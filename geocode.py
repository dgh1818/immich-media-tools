import json
import math
import os
import uuid
from contextlib import contextmanager
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener


def database_defaults():
    return {
        'host': os.getenv('CID_DB_HOST', ''),
        'port': os.getenv('CID_DB_PORT', '5432'),
        'user': os.getenv('CID_DB_USER', 'postgres'),
        'database': os.getenv('CID_DB_NAME', 'immich'),
        'hasPassword': bool(os.getenv('CID_DB_PASSWORD')),
    }


def database_config(data):
    defaults = database_defaults()
    host = str(data.get('host') or defaults['host']).strip()
    user = str(data.get('user') or defaults['user']).strip()
    name = str(data.get('database') or defaults['database']).strip()
    try:
        port = int(data.get('port') or defaults['port'])
    except (TypeError, ValueError) as error:
        raise ValueError('数据库端口无效') from error
    password = data.get('password') or ''
    if not password and (host, str(port), user, name) == (defaults['host'], defaults['port'], defaults['user'], defaults['database']):
        password = os.getenv('CID_DB_PASSWORD', '')
    if not host or not user or not name or not password or not 1 <= port <= 65535:
        raise ValueError('请填写完整的数据库连接信息')
    return {'host': host, 'port': port, 'user': user, 'dbname': name, 'password': password}


def database_connection(config):
    try:
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(**config, connect_timeout=8, row_factory=dict_row)
    except Exception as error:
        raise ValueError('连接数据库失败，请检查地址、账号、密码及网络') from error


@contextmanager
def database_session(config):
    connection = database_connection(config)
    try:
        with connection:
            yield connection
    except ValueError:
        raise
    except Exception as error:
        raise ValueError('数据库操作失败，请检查 Immich 版本及数据库权限') from error


def verify_database(config, user_id, email):
    with database_session(config) as conn:
        row = conn.execute('SELECT email FROM "user" WHERE id = %s::uuid', (user_id,)).fetchone()
        if not row or row['email'].casefold() != email.casefold():
            raise ValueError('数据库中找不到当前 Immich 账号，请确认连接的是对应服务器')


def list_assets(config, user_id, offset=0, directory=None, ids=None):
    offset = int(offset)
    if offset < 0:
        raise ValueError('分页位置无效')
    query = '''SELECT a.id::text, a."originalFileName", a."originalPath", a.type,
                      e.latitude, e.longitude, e.country, e.state, e.city
               FROM asset AS a JOIN asset_exif AS e ON e."assetId" = a.id
               WHERE a."ownerId" = %s::uuid AND a."deletedAt" IS NULL
                 AND e.latitude IS NOT NULL AND e.longitude IS NOT NULL'''
    params = [user_id]
    if directory:
        prefix = directory.rstrip('/') + '/'
        query += ' AND left(a."originalPath", length(%s)) = %s'
        params.extend([prefix, prefix])
    if ids is not None:
        if not ids or len(ids) > 200:
            raise ValueError('请选择 1 至 200 个资产')
        clean_ids = [str(uuid.UUID(value)) for value in ids]
        query += ' AND a.id = ANY(%s::uuid[])'
        params.append(clean_ids)
    query += ' ORDER BY a."fileCreatedAt" DESC, a.id DESC LIMIT 101 OFFSET %s'
    params.append(offset)
    with database_session(config) as conn:
        rows = conn.execute(query, params).fetchall()
    return {'items': rows[:100], 'hasMore': len(rows) > 100}


def reverse_geocode(key, latitude, longitude):
    if not isinstance(key, str) or not key.strip() or '\n' in key or '\r' in key:
        raise ValueError('请填写 Petal Maps API Key')
    lat, lon = float(latitude), float(longitude)
    if not math.isfinite(lat) or not math.isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError('照片坐标无效')
    payload = json.dumps({'location': {'lat': lat, 'lng': lon}, 'language': 'zh-CN', 'radius': 10}).encode()
    request = Request('https://siteapi.cloud.huawei.com/mapApi/v1/siteService/reverseGeocode', data=payload,
                      headers={'Authorization': 'Bearer ' + key.strip(), 'Content-Type': 'application/json'}, method='POST')
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=20) as response:
            result = json.load(response)
    except HTTPError as error:
        raise ValueError('Petal Maps 请求失败（HTTP %d）' % error.code) from error
    except (URLError, OSError, TimeoutError, ValueError) as error:
        raise ValueError('无法连接 Petal Maps 或解析响应') from error
    if str(result.get('returnCode')) != '0':
        raise ValueError('Petal Maps 返回错误代码：' + str(result.get('returnCode', '未知')))
    sites = result.get('sites') or []
    if not sites or not isinstance(sites[0].get('address'), dict):
        raise ValueError('Petal Maps 没有返回地点')
    address = sites[0]['address']
    country, state = address.get('country') or None, address.get('adminArea') or None
    city = address.get('city') or address.get('locality') or state
    if country == '中国' and state == city:
        city = address.get('tertiaryAdminArea') or city
    if not any((country, state, city)):
        raise ValueError('Petal Maps 未返回国家、省或城市')
    return {'country': country, 'state': state, 'city': city, 'address': sites[0].get('formatAddress') or ''}


def update_asset(config, user_id, old, place):
    values = [place.get(name) or old.get(name) for name in ('country', 'state', 'city')]
    with database_session(config) as conn:
        row = conn.execute('''UPDATE asset_exif AS e SET country = %s, state = %s, city = %s
            FROM asset AS a WHERE a.id = e."assetId" AND a.id = %s::uuid AND a."ownerId" = %s::uuid
              AND a."deletedAt" IS NULL AND e.latitude IS NOT DISTINCT FROM %s
              AND e.longitude IS NOT DISTINCT FROM %s AND e.country IS NOT DISTINCT FROM %s
              AND e.state IS NOT DISTINCT FROM %s AND e.city IS NOT DISTINCT FROM %s
            RETURNING e."assetId"''', values + [old['id'], user_id, old['latitude'], old['longitude'],
                                               old['country'], old['state'], old['city']]).fetchone()
        if not row:
            raise ValueError('照片坐标或地址已发生变化，请重新预览')
    return {'country': values[0], 'state': values[1], 'city': values[2]}
