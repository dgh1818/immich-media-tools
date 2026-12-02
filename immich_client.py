import json
import posixpath
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.request import ProxyHandler, Request, build_opener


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
    def __init__(self, address, root, token='', user_id=''):
        self.address = api_root(address)
        self.root = library_root(root)
        self.token = token
        self.user_id = user_id
        self.email = ''
        self.opener = build_opener(ProxyHandler({}))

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

    def find_asset(self, relative_path, kind):
        path = posixpath.join(self.root, relative_path)
        result = self.request('/search/metadata', {'filter': {'originalPath': {'eq': path}}, 'size': 10})
        assets = result.get('assets', {}) if isinstance(result, dict) else {}
        items = assets.get('items', [])
        matches = [item for item in items if item.get('originalPath') == path
                   and item.get('ownerId') == self.user_id and item.get('type') == kind and item.get('libraryId')]
        if assets.get('nextCursor') or assets.get('nextPage') or len(matches) != 1:
            raise ValueError('未能在当前账户的外部图库唯一找到文件：' + path + '。请检查 Immich 图库根目录及文件是否已导入。')
        return matches[0]

    def resolve_pair(self, image, video):
        photo, motion = self.find_asset(image, 'IMAGE'), self.find_asset(video, 'VIDEO')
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
