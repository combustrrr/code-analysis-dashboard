import io
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.source_snapshot import create, extract
from scripts.code_analysis.source_identity import verify_admitted_source_revision


class SourceSnapshotTests(unittest.TestCase):
    def test_admitted_snapshot_must_match_the_accepted_git_revision(self):
        with patch('scripts.code_analysis.source_identity.subprocess.check_output',
                   return_value='a' * 40 + '\n'):
            verify_admitted_source_revision('git', Path('.source'), 'a' * 40)
            with self.assertRaisesRegex(ValueError, 'immutable SHA'):
                verify_admitted_source_revision('git', Path('.source'), 'b' * 40)

    def test_round_trip_preserves_bounded_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, destination = root / 'source', root / 'destination'
            source.mkdir()
            (source / 'src').mkdir()
            (source / 'src' / 'main.py').write_text('print("ok")\n', encoding='utf-8')
            snapshot = root / 'source.tgz'
            create(source, snapshot)
            extract(snapshot, destination)
            self.assertEqual((destination / 'src' / 'main.py').read_text(), 'print("ok")\n')

    def test_rejects_traversal_and_symlink_pivot_archives(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cases = {
                'traversal.tgz': [('file', '../outside', b'no')],
                'absolute-link.tgz': [('symlink', 'link', '/tmp'), ('file', 'link/payload', b'no')],
                'pivot.tgz': [('symlink', 'link', '../escape'), ('file', 'link/payload', b'no')],
            }
            for name, entries in cases.items():
                snapshot = root / name
                with tarfile.open(snapshot, 'w:gz') as archive:
                    for kind, path, payload in entries:
                        info = tarfile.TarInfo(path)
                        if kind == 'symlink':
                            info.type = tarfile.SYMTYPE
                            info.linkname = payload
                            archive.addfile(info)
                        else:
                            info.size = len(payload)
                            archive.addfile(info, io.BytesIO(payload))
                with self.subTest(name=name), self.assertRaises(ValueError):
                    extract(snapshot, root / f'out-{name}')

    @unittest.skipIf(os.name == 'nt', 'symlink creation commonly requires Windows developer mode')
    def test_create_rejects_source_symlink_escape(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'source'
            source.mkdir()
            (source / 'escape').symlink_to('../outside')
            with self.assertRaises(ValueError):
                create(source, root / 'source.tgz')


if __name__ == '__main__':
    unittest.main()
