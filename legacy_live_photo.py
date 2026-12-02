import ctypes
import errno
import os
import re
import shutil
import tempfile
import uuid
from pathlib import Path

from embedded import embed_pair, open_media, snapshot, sync_directories


NAME = re.compile(r'^IMG_\d{8}_\d{6}(?:_\d+)?$')
VERSION = re.compile(rb'^[vV]\d+_[fF]\d+(_c)?$')


def layout(file):
    size = os.fstat(file.fileno()).st_size
    if size < 64:
        return None
    file.seek(size - 64)
    tail = file.read(64)
    tag = re.fullmatch(rb'LIVE_(\d+)\s*', tail[-20:])
    version = VERSION.fullmatch(tail[-60:-40].strip())
    if not tag or not version:
        return None
    live_size = int(tag.group(1))
    extra = 60 + (4 + int.from_bytes(tail[:4], 'big') if version.group(1) else 0)
    start, end = size - live_size - 40, size - extra
    if live_size <= 20 or start <= 0 or start >= end:
        return None
    file.seek(0)
    if file.read(2) != b'\xff\xd8':
        return None
    file.seek(start + 4)
    if file.read(4) != b'ftyp':
        return None
    return start, end


def inspect_legacy(path):
    with open_media(path) as file:
        return layout(file)


def _copy_range(source, target, count):
    while count:
        chunk = source.read(min(count, 1024 * 1024))
        if not chunk:
            raise ValueError('读取合体动态照片时文件发生变化')
        target.write(chunk)
        count -= len(chunk)
    target.flush()
    os.fsync(target.fileno())


def _publish_directory(source, destination):
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(libc, 'renameat2', None)
    if renameat2 is None:
        raise ValueError('当前系统不支持安全创建输出目录')
    renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    if renameat2(-100, os.fsencode(source), -100, os.fsencode(destination), 1) != 0:
        number = ctypes.get_errno()
        if number == errno.EEXIST:
            raise ValueError('输出目录已存在，请检查后再处理')
        raise OSError(number, os.strerror(number), str(destination))


def extract_legacy(path):
    path = Path(path)
    stem = path.stem.removesuffix('_LIVE')
    if path.suffix.lower() not in ('.jpg', '.jpeg') or not NAME.fullmatch(stem):
        raise ValueError('文件名应为 IMG_日期_时间[_数字].jpg')
    output_root = path.parent / 'Immich-Moving-Photos'
    output_root.mkdir(exist_ok=True)
    if output_root.is_symlink() or not output_root.is_dir():
        raise ValueError('输出目录必须是普通目录')
    destination = output_root / stem
    temporary = Path(tempfile.mkdtemp(prefix='.immich-livephoto-', dir=output_root))
    published = False
    try:
        photo, video = temporary / (stem + '.jpg'), temporary / (stem + '.mp4')
        with open_media(path) as source:
            before = os.fstat(source.fileno())
            bounds = layout(source)
            if bounds is None:
                raise ValueError('没有找到支持的 LIVE_ 合体照片数据')
            start, end = bounds
            source.seek(0)
            with photo.open('xb') as output:
                _copy_range(source, output, start)
            source.seek(start)
            with video.open('xb') as output:
                _copy_range(source, output, end - start)
            if snapshot(before) != snapshot(os.fstat(source.fileno())):
                raise ValueError('处理期间原文件发生变化')
        for result in (photo, video):
            os.utime(result, ns=(before.st_atime_ns, before.st_mtime_ns))
        cid = embed_pair(photo, video, uuid.uuid4())
        _publish_directory(temporary, destination)
        published = True
        fd = os.open(output_root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            sync_directories([fd])
        finally:
            os.close(fd)
        return destination / photo.name, destination / video.name, cid
    finally:
        if not published and temporary.exists():
            shutil.rmtree(temporary)
