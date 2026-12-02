import json
import os
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import embedded
from embedded import embed_pair, fcntl, journal_path, pending_pair, recover_pair


CRASH_SCRIPT = r'''
import os, signal, sys
from pathlib import Path
import embedded

stage, image, video, cid = sys.argv[1:]
image, video = Path(image), Path(video)
video_stat = video.stat()

def is_video(fd):
    if not isinstance(fd, int):
        return False
    info = os.fstat(fd)
    return (info.st_dev, info.st_ino) == (video_stat.st_dev, video_stat.st_ino)

def crash():
    os.kill(os.getpid(), signal.SIGKILL)

if stage in ('before_journal', 'journal_staged'):
    fsync = os.fsync
    def interrupted(fd):
        fsync(fd)
        path = os.readlink('/proc/self/fd/' + str(fd))
        prefix = ('.' + image.name + '.immich-') if stage == 'before_journal' else '.immich-cid-journal-'
        if Path(path).name.startswith(prefix):
            crash()
    embedded.os.fsync = interrupted
elif stage == 'journal_linked':
    link = os.link
    def interrupted(src, dst, *args, **kwargs):
        link(src, dst, *args, **kwargs)
        if Path(dst) == embedded.journal_path(image):
            crash()
    embedded.os.link = interrupted
elif stage in ('one_journal', 'two_journals'):
    create = embedded.create_journal
    def interrupted(path, *args):
        create(path, *args)
        if path == embedded.journal_path(image if stage == 'one_journal' else video):
            crash()
    embedded.create_journal = interrupted
elif stage == 'partial_append':
    write = os.write
    def interrupted(fd, data):
        if is_video(fd):
            write(fd, data[:17])
            crash()
        return write(fd, data)
    embedded.os.write = interrupted
elif stage == 'after_append':
    utime = os.utime
    def interrupted(path, *args, **kwargs):
        if is_video(path):
            crash()
        return utime(path, *args, **kwargs)
    embedded.os.utime = interrupted
elif stage == 'after_video_sync':
    fsync = os.fsync
    def interrupted(fd):
        fsync(fd)
        if is_video(fd):
            crash()
    embedded.os.fsync = interrupted
elif stage == 'after_replace':
    replace = os.replace
    def interrupted(*args):
        replace(*args)
        crash()
    embedded.os.replace = interrupted
elif stage == 'after_one_cleanup':
    unlink = os.unlink
    def interrupted(path, *args, **kwargs):
        unlink(path, *args, **kwargs)
        if Path(path) == embedded.journal_path(image):
            crash()
    embedded.os.unlink = interrupted
elif stage == 'during_rollback':
    utime = os.utime
    def interrupted(path, *args, **kwargs):
        if is_video(path):
            crash()
        return utime(path, *args, **kwargs)
    embedded.os.utime = interrupted
    embedded.recover_pair(image, video)
    raise SystemExit('recovery unexpectedly finished')
else:
    raise SystemExit('unknown stage')
embedded.embed_pair(image, video, cid)
raise SystemExit('operation unexpectedly finished')
'''


def box(name, data=b''):
    return struct.pack('>I4s', 8 + len(data), name) + data


@unittest.skipUnless(fcntl is not None and hasattr(os, 'O_DIRECTORY'), 'embedded recovery requires POSIX directory locks')
class EmbeddedTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.image = Path(self.directory.name) / 'test.jpg'
        self.video = Path(self.directory.name) / 'test.mp4'
        self.photo_bytes = b'\xff\xd8\xff\xe0\x00\x04AB\xff\xda\x00\x02xyz\xff\xd9'
        self.video_bytes = box(b'ftyp', b'test') + box(b'moov') + box(b'mdat', b'video')
        self.image.write_bytes(self.photo_bytes)
        self.video.write_bytes(self.video_bytes)
        for item in (self.image, self.video):
            os.utime(item, ns=(1_700_000_000_123_456_789, 1_700_000_000_987_654_321))

    def tearDown(self):
        self.directory.cleanup()

    def test_embedded_data_preserves_media_and_modification_times(self):
        before = [item.stat().st_mtime_ns for item in (self.image, self.video)]
        embed_pair(self.image, self.video, uuid.uuid4())
        image = self.image.read_bytes()
        added = len(image) - len(self.photo_bytes)
        self.assertEqual(image[:8] + image[8 + added:], self.photo_bytes)
        self.assertTrue(self.video.read_bytes().startswith(self.video_bytes))
        self.assertEqual([item.stat().st_mtime_ns for item in (self.image, self.video)], before)

    def test_jpeg_prefix_survives_short_reads(self):
        open_media = embedded.open_media

        class ShortRead:
            def __init__(self, file):
                self.file = file

            def __getattr__(self, name):
                return getattr(self.file, name)

            def read(self, size=-1):
                return self.file.read(min(size, 4))

        @contextmanager
        def open_with_short_reads(path, *args, **kwargs):
            with open_media(path, *args, **kwargs) as file:
                yield ShortRead(file) if path == self.image else file

        with patch.object(embedded, 'open_media', side_effect=open_with_short_reads):
            embed_pair(self.image, self.video, uuid.uuid4())
        image = self.image.read_bytes()
        added = len(image) - len(self.photo_bytes)
        self.assertEqual(image[:8] + image[8 + added:], self.photo_bytes)

    def test_video_rolls_back_if_photo_replace_fails(self):
        mtime = self.video.stat().st_mtime_ns
        with patch('embedded.os.replace', side_effect=OSError('test failure')):
            with self.assertRaises(OSError):
                embed_pair(self.image, self.video, uuid.uuid4())
        self.assertEqual(self.image.read_bytes(), self.photo_bytes)
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertEqual(self.video.stat().st_mtime_ns, mtime)

    def test_video_with_multiple_hardlinks_is_never_modified(self):
        other = self.video.with_name('another-reference.mp4')
        os.link(self.video, other)
        before = self.video.stat().st_mtime_ns
        with self.assertRaisesRegex(ValueError, '硬链接'):
            embed_pair(self.image, self.video, uuid.uuid4())
        self.assertEqual(self.image.read_bytes(), self.photo_bytes)
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertEqual(other.read_bytes(), self.video_bytes)
        self.assertEqual(self.video.stat().st_mtime_ns, before)
        self.assertFalse(pending_pair(self.image, self.video))

    def test_hardlink_added_before_append_leaves_recovery_record(self):
        create = embedded.create_journal
        other = self.video.with_name('new-reference.mp4')

        def add_hardlink(path, data, directories):
            create(path, data, directories)
            if path == journal_path(self.video):
                os.link(self.video, other)

        with patch('embedded.create_journal', side_effect=add_hardlink):
            with self.assertRaisesRegex(ValueError, '无法自动恢复'):
                embed_pair(self.image, self.video, uuid.uuid4())
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertEqual(other.read_bytes(), self.video_bytes)
        self.assertTrue(pending_pair(self.image, self.video))
        other.unlink()
        self.assertIsNone(recover_pair(self.image, self.video))

    def test_photo_with_multiple_hardlinks_is_never_replaced(self):
        other = self.image.with_name('another-reference.jpg')
        os.link(self.image, other)
        with self.assertRaisesRegex(ValueError, '硬链接'):
            embed_pair(self.image, self.video, uuid.uuid4())
        self.assertEqual(self.image.read_bytes(), self.photo_bytes)
        self.assertEqual(other.read_bytes(), self.photo_bytes)
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertFalse(pending_pair(self.image, self.video))

    def test_short_video_write_rolls_back(self):
        write = os.write

        def short_write(fd, data):
            return write(fd, data[:17])

        with patch('embedded.os.write', side_effect=short_write):
            with self.assertRaisesRegex(OSError, '无法完整写入'):
                embed_pair(self.image, self.video, uuid.uuid4())
        self.assertEqual(self.image.read_bytes(), self.photo_bytes)
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertFalse(pending_pair(self.image, self.video))

    def test_changed_prepared_photo_is_never_installed(self):
        utime = os.utime
        changed = False
        video_stat = self.video.stat()

        def change_after_append(path, *args, **kwargs):
            nonlocal changed
            result = utime(path, *args, **kwargs)
            if isinstance(path, int):
                info = os.fstat(path)
                if (info.st_dev, info.st_ino) == (video_stat.st_dev, video_stat.st_ino) and not changed:
                    changed = True
                    record = json.loads(journal_path(self.image).read_text(encoding='utf-8'))
                    (self.image.parent / record['temporary']).write_bytes(b'changed by another process')
            return result

        with patch('embedded.os.utime', side_effect=change_after_append):
            with self.assertRaisesRegex(ValueError, '无法自动恢复'):
                embed_pair(self.image, self.video, uuid.uuid4())
        self.assertTrue(changed)
        self.assertEqual(self.image.read_bytes(), self.photo_bytes)
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertTrue(pending_pair(self.image, self.video))

    def test_pre_epoch_video_timestamp_is_preserved(self):
        try:
            os.utime(self.video, ns=(-2_000_000_000, -1_000_000_000))
        except OSError:
            self.skipTest('test filesystem does not support pre-epoch timestamps')
        before = self.video.stat().st_mtime_ns
        if before >= 0:
            self.skipTest('test filesystem did not preserve the pre-epoch timestamp')
        embed_pair(self.image, self.video, uuid.uuid4())
        self.assertEqual(self.video.stat().st_mtime_ns, before)

    def test_permissions_and_extended_attributes_survive_replacement(self):
        self.image.chmod(0o640)
        try:
            os.setxattr(self.image, 'user.immich-test', b'example')
        except (AttributeError, OSError):
            self.skipTest('test filesystem does not support user extended attributes')
        before = self.image.stat()
        embed_pair(self.image, self.video, uuid.uuid4())
        after = self.image.stat()
        self.assertEqual((after.st_uid, after.st_gid, after.st_mode, after.st_mtime_ns),
                         (before.st_uid, before.st_gid, before.st_mode, before.st_mtime_ns))
        self.assertEqual(os.getxattr(self.image, 'user.immich-test'), b'example')

    def test_media_mutation_follows_durable_records_and_video_sync(self):
        sync, write, utime, replace = os.fsync, os.write, os.utime, os.replace
        events = []
        video_identity = (self.video.stat().st_dev, self.video.stat().st_ino)

        def sync_checked(fd):
            info = os.fstat(fd)
            sync(fd)
            events.append(('sync', (info.st_dev, info.st_ino), stat.S_ISDIR(info.st_mode)))

        def write_checked(fd, data):
            for path in (journal_path(self.image), journal_path(self.video)):
                info = path.stat()
                self.assertIn(('sync', (info.st_dev, info.st_ino), False), events)
            record = json.loads(journal_path(self.image).read_text(encoding='utf-8'))
            new = record['new_image']
            self.assertIn(('sync', (new['st_dev'], new['st_ino']), False), events)
            directory = self.image.parent.stat()
            self.assertIn(('sync', (directory.st_dev, directory.st_ino), True), events)
            events.append(('append',))
            return write(fd, data)

        def utime_checked(path, *args, **kwargs):
            result = utime(path, *args, **kwargs)
            if isinstance(path, int):
                info = os.fstat(path)
                if (info.st_dev, info.st_ino) == video_identity:
                    events.append(('video-time',))
            return result

        def replace_checked(*args):
            self.assertIn(('append',), events)
            time_index = events.index(('video-time',))
            self.assertIn(('sync', video_identity, False), events[time_index + 1:])
            return replace(*args)

        with patch('embedded.os.fsync', side_effect=sync_checked), \
                patch('embedded.os.write', side_effect=write_checked), \
                patch('embedded.os.utime', side_effect=utime_checked), \
                patch('embedded.os.replace', side_effect=replace_checked):
            embed_pair(self.image, self.video, uuid.uuid4())

    @unittest.skipUnless(sys.platform.startswith('linux'), 'requires sparse files on Linux')
    def test_large_sparse_video_uses_small_reads_and_no_video_copy(self):
        prefix = box(b'ftyp', b'test') + box(b'moov')
        media_box_size = 3 * 1024 * 1024 * 1024
        with self.video.open('wb') as output:
            output.write(prefix + struct.pack('>I4s', media_box_size, b'mdat'))
            output.truncate(len(prefix) + media_box_size)
        before = self.video.stat()
        opened = embedded.open_media
        reads = []

        class CountedFile:
            def __init__(self, file):
                self.file = file

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return self.file.__exit__(*args)

            def __getattr__(self, name):
                return getattr(self.file, name)

            def read(self, size=-1):
                if size < 0:
                    raise AssertionError('the complete video must not be read')
                result = self.file.read(size)
                reads.append(len(result))
                return result

        def open_counted(path, writable=False):
            file = opened(path, writable)
            return CountedFile(file) if path == self.video else file

        with patch('embedded.open_media', side_effect=open_counted):
            embed_pair(self.image, self.video, uuid.uuid4())
        after = self.video.stat()
        self.assertGreater(after.st_size, before.st_size)
        self.assertEqual(after.st_mtime_ns, before.st_mtime_ns)
        self.assertLess(sum(reads), 300 * 1024)
        self.assertLess(after.st_blocks * 512, 4 * 1024 * 1024)

    def test_directory_sync_failure_does_not_change_media(self):
        sync = os.fsync

        def sync_checked(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError('directory sync unsupported')
            return sync(fd)

        with patch('embedded.os.fsync', side_effect=sync_checked):
            with self.assertRaisesRegex(OSError, 'directory sync unsupported'):
                embed_pair(self.image, self.video, uuid.uuid4())
        self.assertEqual(self.image.read_bytes(), self.photo_bytes)
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertFalse(pending_pair(self.image, self.video))

    def crash(self, stage, cid, image=None, video=None):
        result = subprocess.run([sys.executable, '-c', CRASH_SCRIPT, stage,
                                 str(image or self.image), str(video or self.video), str(cid)],
                                cwd=Path(__file__).resolve().parent.parent,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stdout + result.stderr)

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL and directory locking require POSIX')
    def test_sigkill_at_each_write_boundary_recovers_and_retries(self):
        for stage in ('before_journal', 'journal_staged', 'journal_linked', 'one_journal', 'two_journals',
                      'partial_append', 'after_append',
                      'after_video_sync', 'after_replace', 'after_one_cleanup'):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as directory:
                image = Path(directory) / 'sample.jpg'
                video_dir = Path(directory) / 'videos'
                video_dir.mkdir()
                video = video_dir / 'sample.mp4'
                image.write_bytes(self.photo_bytes)
                video.write_bytes(self.video_bytes)
                for path in (image, video):
                    os.utime(path, ns=(1_700_000_000_123_456_789, 1_700_000_000_987_654_321))
                mtimes = (image.stat().st_mtime_ns, video.stat().st_mtime_ns)
                original_cid, retry_cid = uuid.uuid4(), uuid.uuid4()
                self.crash(stage, original_cid, image, video)
                self.assertEqual(pending_pair(image, video), stage not in ('before_journal', 'journal_staged'))
                result = embed_pair(image, video, retry_cid)
                expected = original_cid if stage in ('after_replace', 'after_one_cleanup') else retry_cid
                self.assertEqual(result, str(expected))
                self.assertFalse(pending_pair(image, video))
                self.assertEqual((image.stat().st_mtime_ns, video.stat().st_mtime_ns), mtimes)
                self.assertEqual(image.read_bytes().count(str(expected).encode()), 1)
                self.assertEqual(video.read_bytes().count(str(expected).encode()), 1)
                self.assertTrue(video.read_bytes().startswith(self.video_bytes))

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL requires POSIX')
    def test_interrupted_rollback_is_itself_recoverable(self):
        cid = uuid.uuid4()
        mtime = self.video.stat().st_mtime_ns
        self.crash('partial_append', cid)
        self.crash('during_rollback', cid)
        self.assertTrue(pending_pair(self.image, self.video))
        self.assertIsNone(recover_pair(self.image, self.video))
        self.assertEqual(self.image.read_bytes(), self.photo_bytes)
        self.assertEqual(self.video.read_bytes(), self.video_bytes)
        self.assertEqual(self.video.stat().st_mtime_ns, mtime)
        self.assertFalse(pending_pair(self.image, self.video))
        self.assertEqual(embed_pair(self.image, self.video, cid), str(cid))

    @unittest.skipUnless(sys.platform.startswith('linux') and os.path.isdir('/dev/shm'), 'requires Linux tmpfs')
    def test_recovery_with_photo_and_video_on_different_filesystems(self):
        with tempfile.TemporaryDirectory(dir='/dev/shm') as directory:
            video = Path(directory) / self.video.name
            video.write_bytes(self.video_bytes)
            if self.image.stat().st_dev == video.stat().st_dev:
                self.skipTest('test directories are on the same filesystem')
            first, second = uuid.uuid4(), uuid.uuid4()
            self.crash('partial_append', first, self.image, video)
            self.assertTrue(journal_path(self.image).is_file())
            self.assertTrue(journal_path(video).is_file())
            self.assertEqual(embed_pair(self.image, video, second), str(second))
            self.assertTrue(video.read_bytes().startswith(self.video_bytes))
            self.assertFalse(pending_pair(self.image, video))

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL requires POSIX')
    def test_recovery_refuses_changed_video_tail(self):
        self.crash('partial_append', uuid.uuid4())
        damaged = self.video.read_bytes()[:-1] + b'!'
        self.video.write_bytes(damaged)
        with self.assertRaisesRegex(ValueError, '不一致'):
            recover_pair(self.image, self.video)
        self.assertEqual(self.video.read_bytes(), damaged)
        self.assertTrue(pending_pair(self.image, self.video))

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL requires POSIX')
    def test_recovery_refuses_changed_original_video_bytes(self):
        self.crash('partial_append', uuid.uuid4())
        data = bytearray(self.video.read_bytes())
        data[10] ^= 1
        self.video.write_bytes(data)
        with self.assertRaisesRegex(ValueError, '视频原有内容'):
            recover_pair(self.image, self.video)
        self.assertEqual(self.video.read_bytes(), bytes(data))
        self.assertTrue(pending_pair(self.image, self.video))

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL requires POSIX')
    def test_recovery_refuses_replaced_photo(self):
        self.crash('partial_append', uuid.uuid4())
        replacement = self.image.with_name('replacement.jpg')
        replacement.write_bytes(b'an externally changed photo')
        os.replace(replacement, self.image)
        before = self.video.read_bytes()
        with self.assertRaisesRegex(ValueError, '未自动恢复'):
            recover_pair(self.image, self.video)
        self.assertEqual(self.image.read_bytes(), b'an externally changed photo')
        self.assertEqual(self.video.read_bytes(), before)
        self.assertTrue(pending_pair(self.image, self.video))

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL requires POSIX')
    def test_recovery_refuses_video_hardlink_added_after_crash(self):
        self.crash('partial_append', uuid.uuid4())
        other = self.video.with_name('hardlink.mp4')
        os.link(self.video, other)
        before = self.video.read_bytes()
        with self.assertRaisesRegex(ValueError, '未自动恢复'):
            recover_pair(self.image, self.video)
        self.assertEqual(self.video.read_bytes(), before)
        self.assertEqual(other.read_bytes(), before)
        self.assertTrue(pending_pair(self.image, self.video))
        other.unlink()
        self.assertIsNone(recover_pair(self.image, self.video))
        self.assertEqual(self.video.read_bytes(), self.video_bytes)

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL requires POSIX')
    def test_recovery_refuses_wrong_pair_or_conflicting_journal(self):
        self.crash('partial_append', uuid.uuid4())
        before = self.video.read_bytes()
        other = self.video.with_name('other.mp4')
        other.write_bytes(self.video_bytes)
        with self.assertRaisesRegex(ValueError, '不属于'):
            recover_pair(self.image, other)
        journal_path(self.video).write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '不属于'):
            recover_pair(self.image, self.video)
        self.assertEqual(self.video.read_bytes(), before)
        self.assertTrue(pending_pair(self.image, self.video))

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL requires POSIX')
    def test_web_retry_recovers_before_checking_existing_identifiers(self):
        with patch.dict(os.environ, {'CID_MEDIA_ROOT': self.directory.name}):
            import app
        original_cid = uuid.uuid4()
        self.crash('after_replace', original_cid)
        with patch.object(app, 'ROOT', Path(self.directory.name)), \
                patch.object(app, 'metadata', side_effect=AssertionError('metadata must not block recovery')):
            self.assertTrue(app.scan('.')['pairs'][0]['pendingRecovery'])
            self.assertEqual(app.write_pair(self.image, self.video, uuid.uuid4(), 'embedded'), str(original_cid))
        self.assertFalse(pending_pair(self.image, self.video))

    @unittest.skipUnless(os.name == 'posix', 'SIGKILL requires POSIX')
    def test_web_retry_rolls_back_before_metadata_then_writes(self):
        with patch.dict(os.environ, {'CID_MEDIA_ROOT': self.directory.name}):
            import app
        self.crash('partial_append', uuid.uuid4())

        def metadata_after_recovery(image, video):
            self.assertEqual(image.read_bytes(), self.photo_bytes)
            self.assertEqual(video.read_bytes(), self.video_bytes)
            return [{}, {}]

        cid = uuid.uuid4()
        with patch.object(app, 'ROOT', Path(self.directory.name)), \
                patch.object(app, 'metadata', side_effect=metadata_after_recovery):
            self.assertEqual(app.write_pair(self.image, self.video, cid, 'embedded'), str(cid))
        self.assertFalse(pending_pair(self.image, self.video))


if __name__ == '__main__':
    unittest.main()
