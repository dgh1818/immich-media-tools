import os
import shutil
import stat
import struct
import tempfile
import uuid
from pathlib import Path


XMP_HEADER = b'http://ns.adobe.com/xap/1.0/\x00'
XMP_UUID = uuid.UUID('be7acfcb-97a9-42e8-9c71-999491e3afac').bytes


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
    return (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) == (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)


def embed_pair(image, video, cid):
    if image.suffix.lower() not in ('.jpg', '.jpeg') or video.suffix.lower() != '.mp4':
        raise ValueError('内嵌模式目前支持 JPEG 照片与 MP4 视频')
    packet = xmp_packet(cid)
    jpeg_payload = XMP_HEADER + packet
    jpeg_segment = b'\xff\xe1' + struct.pack('>H', len(jpeg_payload) + 2) + jpeg_payload
    video_box = struct.pack('>I4s', 24 + len(packet), b'uuid') + XMP_UUID + packet
    temporary = None
    with image.open('rb') as photo, video.open('r+b', buffering=0) as motion:
        photo_stat, motion_stat = os.fstat(photo.fileno()), os.fstat(motion.fileno())
        if photo_stat.st_nlink != 1 or (hasattr(os, 'geteuid') and os.geteuid() not in (0, photo_stat.st_uid)):
            raise ValueError('照片的文件所有者或硬链接不适合安全内嵌')
        if hasattr(os, 'geteuid') and os.geteuid() not in (0, motion_stat.st_uid):
            raise ValueError('当前用户不能保留视频的修改时间，请调整文件所有者或容器用户')
        insert_at = jpeg_insert_position(photo)
        video_size = check_mp4(motion)
        try:
            fd, temporary = tempfile.mkstemp(prefix='.' + image.name + '.immich-', dir=image.parent)
            with os.fdopen(fd, 'wb') as output:
                photo.seek(0)
                output.write(photo.read(insert_at))
                output.write(jpeg_segment)
                shutil.copyfileobj(photo, output, 1024 * 1024)
                output.flush()
                os.fsync(output.fileno())
                if hasattr(os, 'fchown'):
                    os.fchown(output.fileno(), photo_stat.st_uid, photo_stat.st_gid)
            shutil.copystat(image, temporary, follow_symlinks=False)
            os.utime(temporary, ns=(photo_stat.st_atime_ns, photo_stat.st_mtime_ns))
            temporary_stat = os.stat(temporary)
            if ((temporary_stat.st_uid, temporary_stat.st_gid, stat.S_IMODE(temporary_stat.st_mode), temporary_stat.st_mtime_ns)
                    != (photo_stat.st_uid, photo_stat.st_gid, stat.S_IMODE(photo_stat.st_mode), photo_stat.st_mtime_ns)):
                raise ValueError('无法完整保留照片的权限或修改时间')
            if hasattr(os, 'listxattr'):
                for name in os.listxattr(photo.fileno()):
                    if os.getxattr(photo.fileno(), name) != os.getxattr(temporary, name):
                        raise ValueError('无法完整保留照片的扩展属性')
            if not unchanged(photo_stat, image.stat()) or not unchanged(motion_stat, video.stat()):
                raise ValueError('处理期间媒体文件发生变化，请重新扫描')
            try:
                motion.seek(video_size)
                written = motion.write(video_box)
                if written != len(video_box):
                    raise OSError('无法完整写入视频配对标识')
                motion.flush()
                os.fsync(motion.fileno())
                os.utime(motion.fileno(), ns=(motion_stat.st_atime_ns, motion_stat.st_mtime_ns))
                if os.fstat(motion.fileno()).st_mtime_ns != motion_stat.st_mtime_ns:
                    raise OSError('无法完整保留视频的修改时间')
                os.replace(temporary, image)
                temporary = None
            except Exception as error:
                current = os.fstat(motion.fileno())
                if video_size <= current.st_size <= video_size + len(video_box):
                    motion.seek(video_size)
                    if motion.read(current.st_size - video_size) == video_box[:current.st_size - video_size]:
                        motion.truncate(video_size)
                        os.fsync(motion.fileno())
                        os.utime(motion.fileno(), ns=(motion_stat.st_atime_ns, motion_stat.st_mtime_ns))
                        raise
                raise ValueError('视频在处理期间发生变化，未自动回退，请核对文件') from error
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)
    return str(cid)
