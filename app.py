import base64
import hashlib
import hmac
import json
import mimetypes
import os
import posixpath
import re
import secrets
import subprocess
import threading
import time
import uuid
from contextlib import nullcontext
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from embedded import embed_pair, fcntl, lock_pair, pending_pair, recover_pair
from geocode import database_config, database_defaults, list_assets, reverse_geocode, update_asset, verify_database
from immich_client import ImmichClient
from legacy_live_photo import extract_legacy, inspect_legacy


ROOT = Path(os.environ.get('CID_MEDIA_ROOT', '/media')).resolve(strict=True)
STATE_DIR = Path(os.environ.get('CID_STATE_DIR', str(Path(__file__).with_name('state'))))
AUTH_FILE = STATE_DIR / 'auth.json'
GEO_KEY_FILE = STATE_DIR / '.env'
EXIFTOOL = os.environ.get('CID_EXIFTOOL', 'exiftool')
FFPROBE = os.environ.get('CID_FFPROBE', 'ffprobe')
IMAGES = {'.jpg', '.jpeg', '.heic', '.heif'}
VIDEOS = {'.mp4', '.mov', '.m4v', '.3gp', '.avi', '.mkv', '.webm'}
MAX_PAIRS = 3000
WRITE_LOCK = threading.Lock()
AUTH_LOCK = threading.RLock()
AUTH_RECORD = None
SESSIONS = {}
IMMICH_CONNECTIONS = {}
GEO_CONNECTIONS = {}
GEO_PREVIEWS = {}
GEO_CACHE = {}
SESSION_SECONDS = 7 * 24 * 60 * 60
HTML = Path(__file__).with_name('index.html').read_bytes()
I18N = Path(__file__).with_name('i18n.js').read_bytes()


def read_geo_key():
    if not GEO_KEY_FILE.exists():
        return ''
    for line in GEO_KEY_FILE.read_text(encoding='utf-8').splitlines():
        name, separator, value = line.partition('=')
        if separator and name == 'PETALMAP_API_KEY':
            try:
                key = json.loads(value)
            except ValueError:
                raise ValueError('已保存的 Petal Maps Key 格式无效') from None
            if not isinstance(key, str):
                raise ValueError('已保存的 Petal Maps Key 格式无效')
            return key
    return ''


def save_geo_key(key):
    if not isinstance(key, str) or not key.strip() or len(key) > 4096 or '\n' in key or '\r' in key:
        raise ValueError('请填写有效的 Petal Maps API Key')
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = STATE_DIR / ('.env-' + uuid.uuid4().hex)
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            output.write('PETALMAP_API_KEY=' + json.dumps(key.strip()) + '\n')
            output.flush()
            os.fsync(output.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, GEO_KEY_FILE)
    finally:
        if temporary.exists():
            temporary.unlink()


def set_password(password):
    global AUTH_RECORD
    if not isinstance(password, str) or not password or len(password) > 1024:
        raise ValueError('请输入有效的密码')
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 390000)
    record = {'salt': base64.b64encode(salt).decode(), 'hash': base64.b64encode(digest).decode()}
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = STATE_DIR / ('.auth-' + uuid.uuid4().hex)
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump(record, output)
            output.flush()
            os.fsync(output.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, AUTH_FILE)
    finally:
        if temporary.exists():
            temporary.unlink()
    AUTH_RECORD = record


def initialize_auth():
    global AUTH_RECORD
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if AUTH_FILE.exists():
        record = json.loads(AUTH_FILE.read_text(encoding='utf-8'))
        if len(base64.b64decode(record['salt'], validate=True)) != 16 or len(base64.b64decode(record['hash'], validate=True)) != 32:
            raise ValueError('密码配置无效')
        AUTH_RECORD = record
    elif os.environ.get('CID_TOOL_PASSWORD'):
        set_password(os.environ['CID_TOOL_PASSWORD'])


def check_password(password):
    if not isinstance(password, str) or len(password) > 1024 or AUTH_RECORD is None:
        return False
    salt = base64.b64decode(AUTH_RECORD['salt'])
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 390000)
    return hmac.compare_digest(digest, base64.b64decode(AUTH_RECORD['hash']))


def new_session():
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = time.monotonic() + SESSION_SECONDS
    return f'cid_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS}'


def media_path(value):
    if not isinstance(value, str):
        raise ValueError('无效的路径')
    relative = Path(value)
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError('路径必须位于挂载的图库内')
    path = ROOT
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError('不支持通过符号链接访问媒体')
    path = path.resolve(strict=True)
    if not path.is_relative_to(ROOT):
        raise ValueError('路径必须位于挂载的图库内')
    return path


def relative(path):
    return path.relative_to(ROOT).as_posix()


def detect_directory_root(client, base):
    directory = relative(base)
    if directory in client.directory_roots:
        return client.directory_roots[directory]
    checked = 0
    for index, (folder, dirs, files) in enumerate(os.walk(base, followlinks=False)):
        if index >= 50:
            break
        folder = Path(folder)
        dirs[:] = sorted(d for d in dirs if not (folder / d).is_symlink())
        for name in sorted(files):
            path = folder / name
            if path.is_symlink() or path.suffix.lower() not in IMAGES | VIDEOS:
                continue
            checked += 1
            root = client.detect_root_from_asset(relative(path), 'IMAGE' if path.suffix.lower() in IMAGES else 'VIDEO')
            if root is not None:
                client.directory_roots[directory] = root
                return root
            if checked >= 10:
                break
        if checked >= 10:
            break
    raise ValueError('无法自动识别图库路径，请确认该目录中有已导入的文件，或在连接 Immich 时手动指定路径。')


def directories(directory):
    base = media_path(directory)
    if not base.is_dir():
        raise ValueError('请选择目录')
    entries = [{'name': entry.name, 'path': relative(Path(entry.path))}
               for entry in os.scandir(base) if entry.is_dir(follow_symlinks=False) and not entry.is_symlink()]
    return {'current': relative(base), 'parent': relative(base.parent) if base != ROOT else None,
            'directories': sorted(entries, key=lambda entry: entry['name'].casefold())}


def pair_paths(image_name, video_name):
    image, video = media_path(image_name), media_path(video_name)
    if (not image.is_file() or not video.is_file() or image.stem != video.stem or image.suffix.lower() not in IMAGES
            or video.suffix.lower() not in VIDEOS):
        raise ValueError('照片和视频必须是主文件名相同的受支持文件')
    return image, video


def existing_sidecars(image, video):
    found = set()
    for original in (image, video):
        names = {original.name.lower() + '.xmp', original.stem.lower() + '.xmp'}
        found.update(relative(entry) for entry in original.parent.iterdir() if entry.name.lower() in names)
    return sorted(found)


def scan(directory, cross_directory=False):
    base = media_path(directory)
    if not base.is_dir():
        raise ValueError('请选择目录')
    pairs, ambiguous, all_groups, unreadable = [], 0, {}, []
    truncated = False
    def on_error(error):
        unreadable.append(relative(Path(error.filename)) if error.filename else '未知目录')

    for folder, dirs, files in os.walk(base, followlinks=False, onerror=on_error):
        folder = Path(folder)
        dirs[:] = sorted(d for d in dirs if not (folder / d).is_symlink())
        groups = all_groups if cross_directory else {}
        file_names = {name.lower() for name in files}
        for name in sorted(files):
            path = folder / name
            if path.is_symlink():
                continue
            suffix = path.suffix.lower()
            if suffix in IMAGES or suffix in VIDEOS:
                group = groups.setdefault(path.stem, [[], []])
                has_sidecar = (name.lower() + '.xmp' in file_names or path.stem.lower() + '.xmp' in file_names)
                group[0 if suffix in IMAGES else 1].append((path, has_sidecar))
        if cross_directory:
            continue
        for stem, (images, videos) in sorted(groups.items()):
            if not images or not videos:
                continue
            if len(images) != 1 or len(videos) != 1:
                ambiguous += 1
                continue
            (image, image_sidecar), (video, video_sidecar) = images[0], videos[0]
            pair = {'image': relative(image), 'video': relative(video),
                    'hasSidecar': image_sidecar or video_sidecar}
            if pending_pair(image, video):
                pair['pendingRecovery'] = True
            pairs.append(pair)
            if len(pairs) >= MAX_PAIRS:
                truncated = True
                break
        if truncated:
            break
    if cross_directory:
        for stem, (images, videos) in sorted(all_groups.items()):
            if not images or not videos:
                continue
            multiple = len(images) > 1 or len(videos) > 1
            ambiguous += int(multiple)
            for image, image_sidecar in images:
                for video, video_sidecar in sorted(videos, key=lambda item: (item[0].parent != image.parent, str(item[0]))):
                    pair = {'image': relative(image), 'video': relative(video),
                            'hasSidecar': image_sidecar or video_sidecar, 'ambiguous': multiple}
                    if pending_pair(image, video):
                        pair['pendingRecovery'] = True
                    pairs.append(pair)
                    if len(pairs) >= MAX_PAIRS:
                        truncated = True
                        break
                if truncated:
                    break
            if truncated:
                break
    return {'pairs': pairs, 'ambiguous': ambiguous, 'truncated': truncated, 'unreadable': unreadable}


def scan_legacy(directory):
    base = media_path(directory)
    if not base.is_dir():
        raise ValueError('请选择目录')
    items, unreadable = [], []
    def on_error(error):
        unreadable.append(relative(Path(error.filename)) if error.filename else '未知目录')
    for folder, dirs, files in os.walk(base, followlinks=False, onerror=on_error):
        folder = Path(folder)
        dirs[:] = sorted(d for d in dirs if d != 'Immich-Moving-Photos' and not (folder / d).is_symlink())
        for name in sorted(files):
            path = folder / name
            if path.is_symlink() or path.suffix.lower() not in ('.jpg', '.jpeg'):
                continue
            try:
                if inspect_legacy(path):
                    items.append({'image': relative(path)})
                    if len(items) >= MAX_PAIRS:
                        return {'items': items, 'unreadable': unreadable, 'truncated': True}
            except (OSError, ValueError):
                unreadable.append(relative(path))
    return {'items': items, 'unreadable': unreadable, 'truncated': False}


def metadata(image, video):
    command = [EXIFTOOL, '-j', '-G1', '-a', '-n', '-Make', '-Model', '-DateTimeOriginal', '-XMP',
               '-ContentIdentifier', '-MediaGroupUUID', str(image), str(video)]
    result = subprocess.run(command, capture_output=True, timeout=45, check=True)
    tags = json.loads(result.stdout.decode('utf-8-sig'))
    if len(tags) != 2 or any('Error' in item for item in tags):
        raise ValueError('无法读取原始文件的元数据')
    return tags


def existing_identifiers(tags):
    return [str(value) for item in tags for key, value in item.items()
            if key.rsplit(':', 1)[-1].lower() in {'contentidentifier', 'mediagroupuuid'} and value]


def inspect(image, video):
    tags = metadata(image, video)
    photo = {key.rsplit(':', 1)[-1]: value for key, value in tags[0].items()}
    result = {'make': photo.get('Make'), 'model': photo.get('Model'),
              'date': photo.get('DateTimeOriginal'), 'existingIds': existing_identifiers(tags),
              'sidecars': existing_sidecars(image, video)}
    try:
        probe = subprocess.run([FFPROBE, '-v', 'error', '-show_entries',
                                'format=duration:format_tags', '-of', 'json', str(video)],
                               capture_output=True, timeout=30, check=True)
        data = json.loads(probe.stdout.decode('utf-8'))['format']
        video_tags = data.get('tags', {})
        result.update({'duration': data.get('duration'),
                       'coverTime': video_tags.get('com.openharmony.covertime'),
                       'videoId': video_tags.get('com.openharmony.videoId')})
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        result['probeError'] = '无法读取视频详情'
    return result


def write_pair(image, video, cid, mode='sidecar'):
    if mode == 'sidecar' and fcntl is None and not pending_pair(image, video):
        return _write_pair(image, video, cid, mode, None)
    with lock_pair(image, video) as directories:
        recovered = recover_pair(image, video, directories)
        if recovered:
            if mode != 'embedded' or existing_sidecars(image, video):
                raise ValueError(f'上次内嵌写入已完成，CID 为 {recovered}；请重新扫描核查')
            return recovered
        return _write_pair(image, video, cid, mode, directories)


def _write_pair(image, video, cid, mode, directories):
    if existing_sidecars(image, video):
        raise ValueError('已有 XMP，未写入')
    tags = metadata(image, video)
    if existing_identifiers(tags):
        raise ValueError('原文件已有 ContentIdentifier 或 MediaGroupUUID，未写入')
    if mode == 'embedded':
        check_xmp = tags[1:] if image.suffix.lower() in ('.heic', '.heif') else tags
        if any(any(key.rsplit(':', 1)[-1] == 'XMP' for key in item) for item in check_xmp):
            raise ValueError('原文件已包含 XMP，暂不支持内嵌写入')
        return embed_pair(image, video, cid, directories)
    if mode != 'sidecar':
        raise ValueError('无效的写入方式')
    content = ('<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
               '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
               '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
               '<rdf:Description rdf:about="" '
               'xmlns:livephoto="urn:livephoto-cid:1.0" '
               f'livephoto:ContentIdentifier="{cid}"/>'
               '</rdf:RDF></x:xmpmeta>\n<?xpacket end="w"?>\n').encode('utf-8')
    created = []
    try:
        for original in (image, video):
            sidecar = original.with_name(original.name + '.xmp')
            flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
                     | getattr(os, 'O_BINARY', 0))
            fd = os.open(sidecar, flags, 0o644)
            created.append((sidecar, os.fstat(fd).st_ino))
            with os.fdopen(fd, 'wb') as output:
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
    except Exception:
        for path, inode in created:
            try:
                if path.stat().st_ino == inode:
                    path.unlink()
            except OSError:
                pass
        raise
    return str(cid)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def session_token(self):
        try:
            cookie = SimpleCookie()
            cookie.load(self.headers.get('Cookie', ''))
            return cookie['cid_session'].value if 'cid_session' in cookie else ''
        except CookieError:
            return ''

    def authorized(self):
        token = self.session_token()
        with AUTH_LOCK:
            expires = SESSIONS.get(token, 0)
            if expires > time.monotonic():
                return True
            SESSIONS.pop(token, None)
            IMMICH_CONNECTIONS.pop(token, None)
            GEO_CONNECTIONS.pop(token, None)
            GEO_PREVIEWS.pop(token, None)
            GEO_CACHE.pop(token, None)
            return False

    def respond(self, status, data, content_type='application/json; charset=utf-8', cookie=None):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route == '/':
            self.respond(200, HTML, 'text/html; charset=utf-8')
        elif route == '/i18n.js':
            self.respond(200, I18N, 'text/javascript; charset=utf-8')
        elif route == '/api/session':
            self.respond(200, {'authenticated': self.authorized(), 'setupRequired': AUTH_RECORD is None})
        elif not self.authorized():
            self.respond(401, {'error': '请登录'})
        elif route == '/thumbnail':
            try:
                path = media_path(parse_qs(urlsplit(self.path).query)['path'][0])
                if not path.is_file() or path.suffix.lower() not in IMAGES:
                    raise ValueError('不支持的图片文件')
                for tag in ('PreviewImage', 'JpgFromRaw', 'ThumbnailImage'):
                    result = subprocess.run([EXIFTOOL, '-b', '-' + tag, str(path)],
                                            capture_output=True, timeout=30, check=True)
                    if result.stdout.startswith(b'\xff\xd8\xff'):
                        return self.respond(200, result.stdout, 'image/jpeg')
            except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
                pass
            self.respond(404, {'error': '没有可用的图片预览'})
        elif route in ('/media', '/legacy-video'):
            try:
                path = media_path(parse_qs(urlsplit(self.path).query)['path'][0])
                if not path.is_file() or path.suffix.lower() not in IMAGES | VIDEOS:
                    raise ValueError('不支持的媒体文件')
                bounds = inspect_legacy(path) if route == '/legacy-video' else None
                if route == '/legacy-video' and bounds is None:
                    raise ValueError('没有可预览的视频')
                offset = bounds[0] if bounds else 0
                size = bounds[1] - offset if bounds else path.stat().st_size
                start, end = 0, size - 1
                requested = self.headers.get('Range')
                if requested:
                    match = re.fullmatch(r'bytes=(\d+)-(\d*)', requested)
                    if not match:
                        raise ValueError('不支持的范围')
                    start = int(match.group(1))
                    end = min(int(match.group(2)), end) if match.group(2) else end
                    if start > end:
                        raise ValueError('不支持的范围')
            except (OSError, ValueError, KeyError, IndexError):
                return self.respond(404, {'error': '媒体文件不可用'})
            try:
                self.send_response(206 if requested else 200)
                self.send_header('Content-Type', 'video/mp4' if bounds else mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
                self.send_header('Content-Length', str(end - start + 1))
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('X-Content-Type-Options', 'nosniff')
                if requested:
                    self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
                self.end_headers()
                with path.open('rb') as media:
                    media.seek(offset + start)
                    remaining = end - start + 1
                    while remaining:
                        chunk = media.read(min(remaining, 256 * 1024))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (OSError, ConnectionError):
                pass
        else:
            self.respond(404, {'error': '未找到'})

    def do_POST(self):
        origin = self.headers.get('Origin', '')
        if (urlsplit(origin).netloc != self.headers.get('Host')
                or not self.headers.get('Content-Type', '').lower().startswith('application/json')):
            return self.respond(403, {'error': '请求来源无效'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length <= 0 or length > 2_000_000:
                raise ValueError('请求大小无效')
            data = json.loads(self.rfile.read(length))
            path = urlsplit(self.path).path
            if path == '/api/setup':
                with AUTH_LOCK:
                    if AUTH_RECORD is not None:
                        return self.respond(409, {'error': '密码已设置，请登录'})
                    set_password(data.get('password'))
                    return self.respond(200, {'ok': True}, cookie=new_session())
            if path == '/api/login':
                with AUTH_LOCK:
                    if not check_password(data.get('password')):
                        return self.respond(401, {'error': '密码不正确'})
                    return self.respond(200, {'ok': True}, cookie=new_session())
            if not self.authorized():
                return self.respond(401, {'error': '请登录'})
            if path == '/api/password':
                with AUTH_LOCK:
                    if not check_password(data.get('currentPassword')):
                        return self.respond(400, {'error': '当前密码不正确'})
                    set_password(data.get('newPassword'))
                    SESSIONS.clear()
                    IMMICH_CONNECTIONS.clear()
                    GEO_CONNECTIONS.clear()
                    GEO_PREVIEWS.clear()
                    GEO_CACHE.clear()
                    return self.respond(200, {'ok': True}, cookie=new_session())
            if path == '/api/logout':
                with AUTH_LOCK:
                    SESSIONS.pop(self.session_token(), None)
                    IMMICH_CONNECTIONS.pop(self.session_token(), None)
                    GEO_CONNECTIONS.pop(self.session_token(), None)
                    GEO_PREVIEWS.pop(self.session_token(), None)
                    GEO_CACHE.pop(self.session_token(), None)
                return self.respond(200, {'ok': True}, cookie='cid_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')
            if path == '/api/immich/status':
                with AUTH_LOCK:
                    client = IMMICH_CONNECTIONS.get(self.session_token())
                return self.respond(200, {'connected': client is not None,
                                          'address': client.address if client else '',
                                          'root': client.root if client else ''})
            if path == '/api/immich/connect':
                client = ImmichClient(data.get('address', ''), data.get('root', ''), media_root=ROOT)
                client.login(data.get('email'), data.get('password'))
                with AUTH_LOCK:
                    IMMICH_CONNECTIONS[self.session_token()] = client
                    GEO_CONNECTIONS.pop(self.session_token(), None)
                    GEO_PREVIEWS.pop(self.session_token(), None)
                    GEO_CACHE.pop(self.session_token(), None)
                return self.respond(200, {'connected': True, 'address': client.address, 'root': client.root})
            if path == '/api/immich/disconnect':
                with AUTH_LOCK:
                    IMMICH_CONNECTIONS.pop(self.session_token(), None)
                    GEO_CONNECTIONS.pop(self.session_token(), None)
                    GEO_PREVIEWS.pop(self.session_token(), None)
                    GEO_CACHE.pop(self.session_token(), None)
                return self.respond(200, {'connected': False})
            if path == '/api/geo/status':
                token = self.session_token()
                with AUTH_LOCK:
                    config = GEO_CONNECTIONS.get(token)
                    client = IMMICH_CONNECTIONS.get(token)
                    has_key = bool(read_geo_key())
                connected = False
                if config and client:
                    try:
                        verify_database(config, client.user_id, client.email)
                        with AUTH_LOCK:
                            connected = GEO_CONNECTIONS.get(token) is config and IMMICH_CONNECTIONS.get(token) is client
                    except ValueError:
                        pass
                return self.respond(200, {'connected': connected, 'configured': bool(config), 'defaults': database_defaults(), 'hasKey': has_key})
            if path == '/api/geo/key':
                with AUTH_LOCK:
                    save_geo_key(data.get('key'))
                    GEO_CACHE.pop(self.session_token(), None)
                    GEO_CACHE[self.session_token()] = {}
                return self.respond(200, {'saved': True})
            if path == '/api/geo/connect':
                with AUTH_LOCK:
                    client = IMMICH_CONNECTIONS.get(self.session_token())
                if client is None:
                    raise ValueError('请先连接 Immich')
                config = database_config(data)
                verify_database(config, client.user_id, client.email)
                with AUTH_LOCK:
                    GEO_CONNECTIONS[self.session_token()] = config
                    GEO_PREVIEWS[self.session_token()] = {}
                    GEO_CACHE[self.session_token()] = {}
                return self.respond(200, {'connected': True})
            if path in ('/api/geo/assets', '/api/geo/preview', '/api/geo/apply'):
                token = self.session_token()
                with AUTH_LOCK:
                    client = IMMICH_CONNECTIONS.get(token)
                    config = GEO_CONNECTIONS.get(token)
                if client is None or config is None:
                    raise ValueError('请先连接 Immich 和数据库')
                if path == '/api/geo/assets':
                    directory = None
                    if data.get('scope') == 'directory':
                        folder = media_path(data.get('directory', '.'))
                        if not folder.is_dir():
                            raise ValueError('请选择有效的图库目录')
                        root = detect_directory_root(client, folder) if client.automatic_root else client.root
                        directory = posixpath.normpath(posixpath.join(root, relative(folder)))
                    return self.respond(200, list_assets(config, client.user_id, data.get('offset', 0), directory))
                if path == '/api/geo/preview':
                    asset_id = str(uuid.UUID(data['id']))
                    matches = list_assets(config, client.user_id, ids=[asset_id])['items']
                    if len(matches) != 1:
                        raise ValueError('未找到带有坐标的照片或视频')
                    old = matches[0]
                    with AUTH_LOCK:
                        key = data.get('key') or read_geo_key()
                    if not isinstance(key, str):
                        raise ValueError('请填写 Petal Maps API Key')
                    cache_key = (hashlib.sha256(key.encode()).hexdigest(), old['latitude'], old['longitude'])
                    with AUTH_LOCK:
                        place = GEO_CACHE[token].get(cache_key)
                    cached = place is not None
                    if not cached:
                        place = reverse_geocode(key, old['latitude'], old['longitude'])
                    with AUTH_LOCK:
                        GEO_CACHE[token][cache_key] = place
                        GEO_PREVIEWS[token][asset_id] = {'old': old, 'place': place}
                    return self.respond(200, {'old': old, 'place': place, 'cached': cached})
                ids = data.get('ids', [])
                if not isinstance(ids, list) or not ids or len(ids) > 100:
                    raise ValueError('请选择本页已预览的资产')
                results = []
                for value in ids:
                    asset_id = str(uuid.UUID(value))
                    with AUTH_LOCK:
                        preview = GEO_PREVIEWS[token].get(asset_id)
                    try:
                        if not preview:
                            raise ValueError('请先预览地点')
                        place = update_asset(config, client.user_id, preview['old'], preview['place'])
                        with AUTH_LOCK:
                            GEO_PREVIEWS[token].pop(asset_id, None)
                        results.append({'id': asset_id, 'place': place})
                    except ValueError as error:
                        results.append({'id': asset_id, 'error': str(error)})
                return self.respond(200, {'results': results})
            if path == '/api/immich/link':
                with AUTH_LOCK:
                    client = IMMICH_CONNECTIONS.get(self.session_token())
                if client is None:
                    raise ValueError('请先连接 Immich')
                image, video = pair_paths(data['image'], data['video'])
                with WRITE_LOCK, (lock_pair(image, video) if fcntl else nullcontext()):
                    if pending_pair(image, video):
                        raise ValueError('上次内嵌写入尚待恢复，请先选择正确文件并重新执行写入')
                    photo, motion = client.resolve_pair(relative(image), relative(video))
                    return self.respond(200, {'status': client.link(photo, motion)})
            if path == '/api/directories':
                return self.respond(200, directories(data.get('directory', '.')))
            if path == '/api/scan':
                return self.respond(200, scan(data.get('directory', '.'), data.get('crossDirectory') is True))
            if path == '/api/legacy/scan':
                return self.respond(200, scan_legacy(data.get('directory', '.')))
            if path == '/api/legacy/extract':
                selected = data.get('images', [])
                if not isinstance(selected, list) or not selected or len(selected) > MAX_PAIRS:
                    raise ValueError('请选择要提取的合体动态照片')
                results = []
                with WRITE_LOCK:
                    for name in selected:
                        try:
                            image = media_path(name)
                            photo, video, cid = extract_legacy(image)
                            results.append({'image': name, 'photo': relative(photo), 'video': relative(video), 'cid': cid})
                        except (ValueError, OSError, subprocess.SubprocessError) as error:
                            results.append({'image': name, 'error': str(error)})
                return self.respond(200, {'results': results})
            if path == '/api/inspect':
                return self.respond(200, inspect(*pair_paths(data['image'], data['video'])))
            if path == '/api/write':
                selected = data.get('pairs', [])
                if not isinstance(selected, list) or not selected or len(selected) > MAX_PAIRS:
                    raise ValueError('请选择要处理的照片和视频')
                if any(not isinstance(pair, dict) for pair in selected):
                    raise ValueError('文件列表无效')
                custom = data.get('cid', '').strip()
                mode = data.get('mode', 'sidecar')
                if mode not in ('sidecar', 'embedded'):
                    raise ValueError('无效的写入方式')
                if custom and len(selected) != 1:
                    raise ValueError('手动输入的 CID 只能用于一组文件')
                requested = uuid.UUID(custom) if custom else None
                client = None
                if data.get('autoLink') is True:
                    with AUTH_LOCK:
                        client = IMMICH_CONNECTIONS.get(self.session_token())
                    if client is None:
                        raise ValueError('请先连接 Immich，或关闭自动关联')
                results = []
                with WRITE_LOCK:
                    for pair in selected:
                        try:
                            image, video = pair_paths(pair['image'], pair['video'])
                            resolved = client.resolve_pair(relative(image), relative(video)) if client else None
                            cid = write_pair(image, video, requested or uuid.uuid4(), mode)
                            result = {'image': pair['image'], 'cid': cid}
                            if resolved:
                                try:
                                    result['linked'] = client.link(*resolved)
                                except (ValueError, OSError) as error:
                                    result['linkError'] = str(error)
                            results.append(result)
                        except (ValueError, OSError, KeyError, subprocess.SubprocessError, json.JSONDecodeError) as error:
                            results.append({'image': pair.get('image', ''), 'error': str(error)})
                return self.respond(200, {'results': results})
            return self.respond(404, {'error': '未找到'})
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError, json.JSONDecodeError) as error:
            return self.respond(400, {'error': str(error)})


if __name__ == '__main__':
    initialize_auth()
    port = int(os.environ.get('CID_TOOL_PORT', '8765'))
    host = os.environ.get('CID_TOOL_HOST', '0.0.0.0')
    print(f'Live Photo CID tool listening on {host}:{port}', flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
