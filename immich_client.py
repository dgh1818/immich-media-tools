import hashlib
import json
import posixpath
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


def api_root(value):
    parts = urlsplit(value.strip())
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
        raise ValueError('请输入有效的 Immich 地址')
    if parts.query or parts.fragment:
        raise ValueError('Immich 地址不能包含查询参数或锚点')
    path = parts.path.rstrip('/')
    if not path.endswith('/api'):
        path += '/api'
    return urlunsplit((parts.scheme, parts.netloc, path, '', ''))


def library_root(value):
    path = PurePosixPath(value.strip())
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('请填写 Immich 容器内对应图库的绝对路径')
    return str(path)


class ImmichClient:
    def __init__(self, address, root='', token='', user_id='', media_root=None):
        self.address = api_root(address)
        self.root = library_root(root) if root and root.strip() else None
        self.automatic_root = self.root is None
        self.media_root = Path(media_root) if media_root is not None else None
        self.directory_roots = {}
        self.token = token
        self.user_id = user_id
        self.email = ''
        self.opener = build_opener(ProxyHandler({}))
        self.download_opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, path, data=None, method='POST'):
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        body = json.dumps(data, ensure_ascii=False).encode('utf-8') if data is not None else None
        request = Request(self.address + path, data=body, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=20) as response:
                content = response.read()
        except HTTPError as error:
            try:
                detail = json.loads(error.read()).get('message')
            except (ValueError, AttributeError):
                detail = None
            raise ValueError('Immich 请求失败（HTTP %d）%s' % (error.code, ': ' + str(detail) if detail else '')) from error
        except (URLError, TimeoutError, OSError) as error:
            raise ValueError('无法连接 Immich，请检查地址及网络') from error
        return json.loads(content) if content else None

    def login(self, email, password):
        if not isinstance(email, str) or not email.strip() or not isinstance(password, str) or not password:
            raise ValueError('请填写 Immich 邮箱和密码')
        result = self.request('/auth/login', {'email': email.strip(), 'password': password})
        if not isinstance(result, dict) or not result.get('accessToken') or not result.get('userId'):
            raise ValueError('Immich 登录响应不完整')
        self.token, self.user_id = result['accessToken'], result['userId']
        self.email = email.strip()

    def find_asset(self, relative_path, kind, root=None):
        path = posixpath.join(root if root is not None else self.root, relative_path)
        result = self.request('/search/metadata', {'filter': {'originalPath': {'eq': path}}, 'size': 10})
        assets = result.get('assets', {}) if isinstance(result, dict) else {}
        items = assets.get('items', [])
        matches = [item for item in items if item.get('originalPath') == path
                   and item.get('ownerId') == self.user_id and item.get('type') == kind and item.get('libraryId')]
        if assets.get('nextCursor') or assets.get('nextPage') or len(matches) != 1:
            raise AssetLookupError('未能在当前账户的外部图库唯一找到文件：' + path + '。请检查 Immich 图库根目录及文件是否已导入。')
        return matches[0]

    def resolve_pair(self, image, video):
        if self.root is not None:
            root = self.root
            try:
                photo, motion = self.find_asset(image, 'IMAGE', root), self.find_asset(video, 'VIDEO', root)
            except AssetLookupError:
                if not self.automatic_root:
                    raise
            else:
                return self.check_pair(photo, motion)
        photos, videos = self.candidates(image, 'IMAGE'), self.candidates(video, 'VIDEO')
        matches = [(root, photo, motion) for root, photo in photos for other_root, motion in videos
                   if root == other_root and photo['libraryId'] == motion['libraryId']]
        if len(matches) != 1:
            raise ValueError('无法唯一识别图库路径，请确认文件已导入 Immich，或在高级设置中手动指定路径。')
        root, photo, motion = matches[0]
        self.check_pair(photo, motion)
        if not self.same_content(image, photo) or not self.same_content(video, motion):
            raise ValueError('自动识别的文件内容不一致，请检查图库挂载或手动指定路径。')
        self.root = root
        return photo, motion

    def candidates(self, relative_path, kind):
        name = PurePosixPath(relative_path).name
        result = self.request('/search/metadata', {'filter': {'originalFileName': {'eq': name}}, 'size': 100})
        assets = result.get('assets', {}) if isinstance(result, dict) else {}
        if assets.get('nextCursor') or assets.get('nextPage'):
            raise ValueError('同名资产过多，无法自动识别图库路径，请手动指定。')
        suffix = '/' + relative_path
        matches = []
        for item in assets.get('items', []):
            path = item.get('originalPath', '')
            if (item.get('id') and item.get('ownerId') == self.user_id and item.get('type') == kind and item.get('libraryId')
                    and item.get('originalFileName') == name and path.startswith('/') and path.endswith(suffix)):
                matches.append((library_root(path[:-len(suffix)] or '/'), item))
        return matches

    def detect_root_from_asset(self, relative_path, kind):
        matches = self.candidates(relative_path, kind)
        if len(matches) == 1 and self.same_content(relative_path, matches[0][1]):
            return matches[0][0]
        return None

    def same_content(self, relative_path, asset):
        if self.media_root is None:
            raise ValueError('无法读取本地图库进行自动识别，请手动指定路径。')
        request = Request(self.address + '/assets/' + quote(asset['id'], safe='') + '/original',
                          headers={'Authorization': 'Bearer ' + self.token})
        try:
            with (self.media_root / relative_path).open('rb') as local, self.download_opener.open(request, timeout=20) as remote:
                length = getattr(remote, 'headers', {}).get('Content-Length')
                if length and length.isdecimal() and int(length) != (self.media_root / relative_path).stat().st_size:
                    return False

                def digest(stream):
                    result = hashlib.sha256()
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        result.update(chunk)
                    return result.digest()

                return digest(local) == digest(remote)
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            raise ValueError('自动校验媒体失败，请检查 Immich 的原文件下载权限及网络。') from error

    @staticmethod
    def check_pair(photo, motion):
        if photo['libraryId'] != motion['libraryId']:
            raise ValueError('照片和视频在 Immich 中不属于同一个外部图库')
        if photo.get('livePhotoVideoId') not in (None, motion['id']):
            raise ValueError('照片已关联其他视频，请先在 Immich 中确认')
        return photo, motion

    def link(self, photo, motion):
        if photo.get('livePhotoVideoId') == motion['id']:
            return '已关联'
        result = self.request('/assets/' + quote(photo['id'], safe=''),
                              {'livePhotoVideoId': motion['id']}, method='PUT')
        if not isinstance(result, dict) or result.get('livePhotoVideoId') != motion['id']:
            raise ValueError('Immich 未确认照片与视频已关联')
        return '已关联'


class AssetLookupError(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
