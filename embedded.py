import hashlib
import json
import os
import shutil
import stat
import struct
import subprocess
import tempfile
import uuid
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None


XMP_HEADER = b'http://ns.adobe.com/xap/1.0/\x00'
XMP_UUID = uuid.UUID('be7acfcb-97a9-42e8-9c71-999491e3afac').bytes
HEIF_XMP_CONFIG = Path(__file__).with_name('heif_xmp.config')


def xmp_packet(cid):
    return ('<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:livephoto="urn:livephoto-cid:1.0" '
            f'livephoto:ContentIdentifier="{cid}"/>'
            '</rdf:RDF></x:xmpmeta>').encode('utf-8')


def jpeg_insert_position(file):
    if file.read(2) != b'\xff\xd8':
        raise ValueError('不是有效的 JPEG 文件')
    insert = 2
    first = True
    while True:
        prefix = file.read(2)
        if len(prefix) != 2 or prefix[0] != 0xff or prefix[1] in (0x00, 0xff):
            raise ValueError('JPEG 标记格式不受支持')
        marker = prefix[1]
        if marker in (0xda, 0xd9):
            return insert
        if marker in (0x01, *range(0xd0, 0xd8)):
            first = False
            continue
        length_bytes = file.read(2)
        if len(length_bytes) != 2:
            raise ValueError('JPEG 标记不完整')
        length = struct.unpack('>H', length_bytes)[0]
        if length < 2:
            raise ValueError('JPEG 标记长度无效')
        payload = file.read(length - 2)
        if len(payload) != length - 2:
            raise ValueError('JPEG 标记不完整')
        if marker == 0xe1 and (payload.startswith(XMP_HEADER) or payload.startswith(b'http://ns.adobe.com/xmp/extension/')):
            raise ValueError('JPEG 已包含 XMP，请先核查原有元数据')
        if marker == 0xe2 and payload.startswith(b'MPF\x00'):
            raise ValueError('JPEG 包含 MPF 数据，暂不支持内嵌写入')
        if first and marker == 0xe0:
            insert = file.tell()
        first = False


@lru_cache(maxsize=4)
def check_heif_exiftool(executable):
    try:
        result = subprocess.run([executable, '-ver'], capture_output=True, text=True, timeout=15, check=True)
        version = tuple(int(part) for part in result.stdout.strip().split('.'))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise ValueError('无法检查 ExifTool 版本') from error
    if version < (13, 49):
        raise ValueError('HEIC/HEIF 内嵌写入需要 ExifTool 13.49 或更新版本')


def write_heif(photo, output, cid):
    executable = os.environ.get('CID_EXIFTOOL', 'exiftool')
    check_heif_exiftool(executable)
    try:
        result = subprocess.run(
            [executable, '-config', str(HEIF_XMP_CONFIG), '-api', 'largefilesupport=1', '-q', '-o', '-',
             f'-XMP-livephoto:ContentIdentifier={cid}', f'/proc/self/fd/{photo.fileno()}'],
            pass_fds=(photo.fileno(),), stdout=output, stderr=subprocess.PIPE, timeout=120, check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError('无法写入 HEIC/HEIF 元数据') from error
    message = result.stderr.decode('utf-8', 'replace').strip()
    if result.returncode or 'Warning:' in message or 'Error:' in message:
        raise ValueError(f'无法写入 HEIC/HEIF 元数据：{message[:400]}' if message else '无法写入 HEIC/HEIF 元数据')


def check_mp4(file):
    size = os.fstat(file.fileno()).st_size
    position = 0
    kinds = set()
    while position < size:
        file.seek(position)
        header = file.read(8)
        if len(header) != 8:
            raise ValueError('MP4 末尾有无法识别的数据')
        length, kind = struct.unpack('>I4s', header)
        minimum = 8
        if length == 1:
            extended = file.read(8)
            if len(extended) != 8:
                raise ValueError('MP4 box 不完整')
            length = struct.unpack('>Q', extended)[0]
            minimum = 16
        if length == 0 or length < minimum or position + length > size:
            raise ValueError('MP4 box 布局暂不支持低读写写入')
        if kind == b'uuid':
            # Existing UUID boxes may contain XMP or vendor data that needs separate handling.
            raise ValueError('MP4 已包含 UUID box，请先核查原有元数据')
        kinds.add(kind)
        position += length
    if b'ftyp' not in kinds or b'moov' not in kinds or b'mdat' not in kinds:
        raise ValueError('MP4 缺少必要的 box')
    return size


def unchanged(before, after):
    return snapshot(before) == snapshot(after)


def snapshot(value, *, ctime=True):
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_mode', 'st_uid', 'st_gid', 'st_nlink')
    if ctime:
        fields += ('st_ctime_ns',)
    return {field: getattr(value, field) for field in fields}


def video_fingerprint(file, size):
    digest = hashlib.sha256()
    first = min(size, 65536)
    last = max(first, size - 65536)
    for offset, length in ((0, first), (last, size - last)):
        file.seek(offset)
        while length:
            data = file.read(length)
            if not data:
                raise ValueError('读取视频检查数据失败')
            digest.update(data)
            length -= len(data)
    return digest.hexdigest()


def journal_path(path):
    return path.with_name('.' + path.name + '.immich-cid-journal')


def pending_pair(image, video):
    return any(os.path.lexists(journal_path(path)) for path in (image, video))


@contextmanager
def lock_pair(image, video):
    # The Docker deployment is Linux. If directory locks/fsync are unavailable,
    # refusing the operation is safer than promising crash recovery without them.
    if fcntl is None or not hasattr(os, 'O_DIRECTORY'):
        raise ValueError('当前系统不支持安全内嵌写入所需的目录锁和同步')
    directories = []
    try:
        for path in (image.parent, video.parent):
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
            info = os.fstat(fd)
            key = (info.st_dev, info.st_ino)
            if any(item[0] == key for item in directories):
                os.close(fd)
            else:
                directories.append((key, fd))
        directories.sort()
        for _, fd in directories:
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield [fd for _, fd in directories]
    finally:
        for _, fd in reversed(directories):
            os.close(fd)


def sync_directories(directories):
    for fd in directories:
        os.fsync(fd)


def open_media(path, writable=False):
    flags = (os.O_RDWR if writable else os.O_RDONLY) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    fd = os.open(path, flags)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError('媒体必须是普通文件')
    return os.fdopen(fd, 'r+b' if writable else 'rb', buffering=0)


def create_journal(path, data, directories):
    fd, temporary = tempfile.mkstemp(prefix='.immich-cid-journal-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        # A complete, synced record becomes visible atomically and cannot replace
        # another transaction's record, even when the process is killed here.
        os.link(temporary, path)
        os.unlink(temporary)
        sync_directories(directories)
    finally:
        if os.path.lexists(temporary):
            os.unlink(temporary)


def recover_pair(image, video, directories=None):
    if directories is None:
        with lock_pair(image, video) as directories:
            return recover_pair(image, video, directories)
    paths = [journal_path(image), journal_path(video)]
    records = []
    for path in paths:
        try:
            fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
        except FileNotFoundError:
            continue
        with os.fdopen(fd, 'rb') as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ValueError('恢复记录不是普通文件，请人工核查')
            data = source.read(65537)
            if len(data) > 65536:
                raise ValueError('恢复记录无效，请人工核查')
            records.append((path, (info.st_dev, info.st_ino), data))
    if not records:
        return None
    try:
        if any(item[2] != records[0][2] for item in records):
            raise ValueError('恢复记录不一致')
        record = json.loads(records[0][2])
        if (record['version'] != 1 or record['image'] != os.path.abspath(image)
                or record['video'] != os.path.abspath(video)):
            raise ValueError('恢复记录属于另一组文件')
        if not isinstance(record['cid'], str):
            raise ValueError('恢复记录的 CID 无效')
        cid = str(uuid.UUID(record['cid']))
        temporary_name = record['temporary']
        if (not isinstance(temporary_name, str) or Path(temporary_name).name != temporary_name
                or not temporary_name.startswith('.' + image.name + '.immich-')):
            raise ValueError('恢复记录的临时文件名无效')
        old_image, new_image, old_video = record['old_image'], record['new_image'], record['old_video']
        fingerprint = record['video_fingerprint']
        if not isinstance(fingerprint, str) or len(fingerprint) != 64:
            raise ValueError('恢复记录的视频检查数据无效')
        atime = record['video_atime_ns']
        if type(atime) is not int:
            raise ValueError('恢复记录的时间无效')
        fields = {'st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_mode', 'st_uid', 'st_gid', 'st_nlink'}
        for values, expected in ((old_image, fields | {'st_ctime_ns'}), (new_image, fields),
                                 (old_video, fields | {'st_ctime_ns'})):
            if (not isinstance(values, dict) or values.keys() != expected
                    or any(type(value) is not int for value in values.values())
                    or values['st_nlink'] != 1 or not stat.S_ISREG(values['st_mode'])):
                raise ValueError('恢复记录的文件信息无效')
        video_size = old_video['st_size']
        if video_size < 0:
            raise ValueError('恢复记录的视频大小无效')
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise ValueError('恢复记录无效或不属于所选文件，请人工核查') from error

    packet = xmp_packet(cid)
    video_box = struct.pack('>I4s', 24 + len(packet), b'uuid') + XMP_UUID + packet
    temporary = image.parent / temporary_name
    with open_media(image) as photo, open_media(video, writable=True) as motion:
        photo_stat, motion_stat = os.fstat(photo.fileno()), os.fstat(motion.fileno())
        original = snapshot(photo_stat) == old_image
        committed = snapshot(photo_stat, ctime=False) == new_image
        current_video = snapshot(motion_stat, ctime=False)
        expected_video = {key: value for key, value in old_video.items() if key != 'st_ctime_ns'}
        for key in ('st_size', 'st_mtime_ns'):
            current_video.pop(key)
            expected_video.pop(key)
        if (not (original or committed) or current_video != expected_video or motion_stat.st_nlink != 1
                or not video_size <= motion_stat.st_size <= video_size + len(video_box)):
            raise ValueError('媒体在中断后发生变化，未自动恢复，请人工核查')
        if video_fingerprint(motion, video_size) != fingerprint:
            raise ValueError('视频原有内容与恢复记录不一致，未自动恢复，请人工核查')
        motion.seek(video_size)
        tail = motion.read(motion_stat.st_size - video_size)
        if tail != video_box[:len(tail)] or (committed and len(tail) != len(video_box)):
            raise ValueError('视频内容与恢复记录不一致，未自动恢复，请人工核查')
        if (not unchanged(photo_stat, os.stat(image, follow_symlinks=False))
                or not unchanged(motion_stat, os.stat(video, follow_symlinks=False))
                or not unchanged(motion_stat, os.fstat(motion.fileno()))):
            raise ValueError('恢复期间媒体文件发生变化，未自动恢复，请人工核查')
        if original and tail:
            motion.truncate(video_size)
        os.utime(motion.fileno(), ns=(atime, old_video['st_mtime_ns']))
        current = os.fstat(motion.fileno())
        if (current.st_nlink != 1 or current.st_mtime_ns != old_video['st_mtime_ns']
                or current.st_size != video_size + (len(video_box) if committed else 0)):
            raise ValueError('无法完整恢复视频大小或修改时间，请保留恢复记录并核查')
        os.fsync(motion.fileno())
        # A rename must reach disk before either journal is removed.
        sync_directories(directories)

    if os.path.lexists(temporary):
        temp_stat = os.stat(temporary, follow_symlinks=False)
        if snapshot(temp_stat, ctime=False) != new_image:
            raise ValueError('恢复临时文件发生变化，未删除，请人工核查')
        os.unlink(temporary)
    for path, identity, _ in records:
        info = os.stat(path, follow_symlinks=False)
        if (info.st_dev, info.st_ino) != identity:
            raise ValueError('恢复记录发生变化，未删除，请人工核查')
        os.unlink(path)
    sync_directories(directories)
    return cid if committed else None


def embed_pair(image, video, cid, directories=None):
    if directories is None:
        with lock_pair(image, video) as directories:
            return embed_pair(image, video, cid, directories)
    if image.suffix.lower() not in ('.jpg', '.jpeg', '.heic', '.heif') or video.suffix.lower() != '.mp4':
        raise ValueError('内嵌模式目前支持 JPEG、HEIC、HEIF 照片与 MP4 视频')
    recovered = recover_pair(image, video, directories)
    if recovered:
        return recovered
    sync_directories(directories)
    cid = str(uuid.UUID(str(cid)))
    packet = xmp_packet(cid)
    jpeg_payload = XMP_HEADER + packet
    jpeg_segment = b'\xff\xe1' + struct.pack('>H', len(jpeg_payload) + 2) + jpeg_payload
    video_box = struct.pack('>I4s', 24 + len(packet), b'uuid') + XMP_UUID + packet
    temporary = None
    temporary_identity = None
    with open_media(image) as photo, open_media(video, writable=True) as motion:
        photo_stat, motion_stat = os.fstat(photo.fileno()), os.fstat(motion.fileno())
        if photo_stat.st_nlink != 1 or (hasattr(os, 'geteuid') and os.geteuid() not in (0, photo_stat.st_uid)):
            raise ValueError('照片的文件所有者或硬链接不适合安全内嵌')
        if motion_stat.st_nlink != 1:
            raise ValueError('视频存在多个硬链接，不能安全内嵌')
        if hasattr(os, 'geteuid') and os.geteuid() not in (0, motion_stat.st_uid):
            raise ValueError('当前用户不能保留视频的修改时间，请调整文件所有者或容器用户')
        is_heif = image.suffix.lower() in ('.heic', '.heif')
        insert_at = None if is_heif else jpeg_insert_position(photo)
        video_size = check_mp4(motion)
        fingerprint = video_fingerprint(motion, video_size)
        try:
            fd, temporary = tempfile.mkstemp(prefix='.' + image.name + '.immich-', dir=image.parent)
            info = os.fstat(fd)
            temporary_identity = (info.st_dev, info.st_ino)
            with os.fdopen(fd, 'wb') as output:
                if is_heif:
                    write_heif(photo, output, cid)
                else:
                    photo.seek(0)
                    remaining = insert_at
                    while remaining:
                        data = photo.read(remaining)
                        if not data:
                            raise ValueError('读取照片数据失败')
                        output.write(data)
                        remaining -= len(data)
                    output.write(jpeg_segment)
                    shutil.copyfileobj(photo, output, 1024 * 1024)
                output.flush()
                if hasattr(os, 'fchown'):
                    os.fchown(output.fileno(), photo_stat.st_uid, photo_stat.st_gid)
                shutil.copystat(image, temporary, follow_symlinks=False)
                os.utime(temporary, ns=(photo_stat.st_atime_ns, photo_stat.st_mtime_ns))
                output.flush()
                os.fsync(output.fileno())
            temporary_stat = os.stat(temporary, follow_symlinks=False)
            if ((temporary_stat.st_dev, temporary_stat.st_ino) != temporary_identity
                    or temporary_stat.st_nlink != 1 or not stat.S_ISREG(temporary_stat.st_mode)):
                raise ValueError('临时照片发生变化，请重新扫描')
            if ((temporary_stat.st_uid, temporary_stat.st_gid, stat.S_IMODE(temporary_stat.st_mode), temporary_stat.st_mtime_ns)
                    != (photo_stat.st_uid, photo_stat.st_gid, stat.S_IMODE(photo_stat.st_mode), photo_stat.st_mtime_ns)):
                raise ValueError('无法完整保留照片的权限或修改时间')
            if hasattr(os, 'listxattr'):
                for name in os.listxattr(photo.fileno()):
                    if os.getxattr(photo.fileno(), name) != os.getxattr(temporary, name):
                        raise ValueError('无法完整保留照片的扩展属性')
            if (not unchanged(photo_stat, os.stat(image, follow_symlinks=False))
                    or not unchanged(motion_stat, os.stat(video, follow_symlinks=False))
                    or not unchanged(motion_stat, os.fstat(motion.fileno()))):
                raise ValueError('处理期间媒体文件发生变化，请重新扫描')
            record = {'version': 1, 'image': os.path.abspath(image), 'video': os.path.abspath(video),
                      'cid': cid, 'temporary': Path(temporary).name,
                      'old_image': snapshot(photo_stat), 'new_image': snapshot(temporary_stat, ctime=False),
                      'old_video': snapshot(motion_stat), 'video_atime_ns': motion_stat.st_atime_ns,
                      'video_fingerprint': fingerprint}
            data = json.dumps(record, sort_keys=True, separators=(',', ':')).encode('utf-8')
            try:
                # Persist both lookup records and the prepared photo before modifying
                # either media file. Photo and video may be on different filesystems.
                sync_directories(directories)
                for path in (journal_path(image), journal_path(video)):
                    create_journal(path, data, directories)
                if (not unchanged(photo_stat, os.stat(image, follow_symlinks=False))
                        or not unchanged(motion_stat, os.stat(video, follow_symlinks=False))
                        or not unchanged(motion_stat, os.fstat(motion.fileno()))):
                    raise ValueError('处理期间媒体文件发生变化，请重新扫描')
                motion.seek(video_size)
                written = os.write(motion.fileno(), video_box)
                if written != len(video_box):
                    raise OSError('无法完整写入视频配对标识')
                os.utime(motion.fileno(), ns=(motion_stat.st_atime_ns, motion_stat.st_mtime_ns))
                os.fsync(motion.fileno())
                current = os.fstat(motion.fileno())
                video_path_stat = os.stat(video, follow_symlinks=False)
                if (current.st_mtime_ns != motion_stat.st_mtime_ns or current.st_nlink != 1
                        or current.st_size != video_size + len(video_box)
                        or snapshot(current, ctime=False) != snapshot(video_path_stat, ctime=False)):
                    raise OSError('无法完整保留视频的修改时间')
                if not unchanged(photo_stat, os.stat(image, follow_symlinks=False)):
                    raise ValueError('处理期间照片发生变化，请重新扫描')
                if not unchanged(temporary_stat, os.stat(temporary, follow_symlinks=False)):
                    raise ValueError('临时照片发生变化，请重新扫描')
                os.replace(temporary, image)
                temporary = None
                return recover_pair(image, video, directories)
            except Exception as error:
                if pending_pair(image, video):
                    try:
                        recover_pair(image, video, directories)
                    except Exception as recovery_error:
                        raise ValueError(f'写入中断且无法自动恢复，请保留恢复记录并核查：{recovery_error}') from error
                raise
        finally:
            if temporary is not None and not pending_pair(image, video):
                try:
                    info = os.stat(temporary, follow_symlinks=False)
                    if (info.st_dev, info.st_ino) == temporary_identity:
                        os.unlink(temporary)
                except FileNotFoundError:
                    pass
