import pickle
from pathlib import Path

import pytest

import chm.chm as sut
from chm import chmlib

def test_retrieve_closed():
    f = sut.CHMFile()
    assert f.RetrieveObject(1, 0, 100) == (0, b'')

def _test_file(f, filename, exp_size, exp_start):
    succ, ui = f.ResolveObject(filename)
    assert succ == 0

    (size, content) = f.RetrieveObject(ui)
    assert size == exp_size
    assert content.startswith(exp_start)


def test_retrieve():
    f = sut.CHMFile()
    f.LoadCHM("tests/integration/example.chm")

    tt = f.GetTopicsTree()
    assert tt.startswith(b'<!DOCTYPE')

    assert f.GetIndex() is None
    assert f.GetLCID() == (b'iso8859_1', b'Norwegian_Bokmal', b'Western Europe & US')
    assert f.lcid == 0x0414
    assert f.locale_name == 'nb-NO'
    assert f.GetEncoding() is None
    assert f.IsSearchable() == True

    _test_file(f, b'/Documents/Table of Contents.hhc', 566, b'<!DOCTYPE')
    _test_file(f, b'/page 1.html', 170, b'<!DOCTYPE')
    _test_file(f, b'/page 2.html', 181, b'<!DOCTYPE')

    f.CloseCHM()

def test_retrieve_size_offset():
    f = sut.CHMFile()
    f.LoadCHM("tests/integration/example.chm")

    succ, ui = f.ResolveObject(b'/page 1.html')

    (size, content) = f.RetrieveObject(ui, 99)
    assert size == 71
    assert content.startswith(b'head>')

    assert f.RetrieveObject(ui, 99, 10) == (10, b'head>\n  <t')

def test_retrieve_overlong():
    f = sut.CHMFile()
    f.LoadCHM("tests/integration/example.chm")

    succ, ui = f.ResolveObject(b'/page 1.html')

    assert f.RetrieveObject(ui, 10, 170) == (0, b'')


def test_retrieve_enumerated_duplicate_paths(tmp_path):
    source = Path('tests/integration/example.chm')
    first, second = b'/page 1.html', b'/page 2.html'
    duplicate = tmp_path / 'duplicate.chm'
    duplicate.write_bytes(source.read_bytes().replace(second, first, 1))

    original = sut.CHMFile()
    modified = sut.CHMFile()
    assert original.LoadCHM(str(source)) == 1
    assert modified.LoadCHM(str(duplicate)) == 1
    try:
        expected = [original.RetrieveObject(original.ResolveObject(path)[1])
                    for path in (first, second)]
        assert expected[0][1] != expected[1][1]

        entries = []

        def collect(handle, info, context):
            if info.path == first:
                entries.append(info)

        chmlib.chm_enumerate_dir(modified.file, b'/', chmlib.CHM_ENUMERATE_NORMAL,
                                 collect, None)
        assert [modified.RetrieveObject(info) for info in entries] == expected

        _, resolved = modified.ResolveObject(first)
        assert modified.RetrieveObject(resolved) == expected[0]
    finally:
        original.CloseCHM()
        modified.CloseCHM()


def test_resolved_entry_handle_lifetime():
    filename = 'tests/integration/example.chm'
    first = chmlib.chm_open(filename)
    second = chmlib.chm_open(filename)
    assert first is not None and second is not None
    try:
        status, info = chmlib.chm_resolve_object(first, b'/page 1.html')
        assert status == chmlib.CHM_RESOLVE_SUCCESS
        assert isinstance(info, tuple)
        assert info._fields == ('start', 'length', 'space', 'flags', 'path')

        expected = chmlib.chm_retrieve_object(first, info, 99, 10)
        assert expected == (10, b'head>\n  <t')
        with pytest.raises(ValueError, match='belongs to another archive'):
            chmlib.chm_retrieve_object(second, info, 99, 10)

        restored = pickle.loads(pickle.dumps(info))
        assert restored == info
        assert chmlib.chm_retrieve_object(second, restored, 99, 10) == expected

        chmlib.chm_close(first)
        with pytest.raises(RuntimeError, match='closed'):
            chmlib.chm_retrieve_object(first, info, 99, 10)
    finally:
        chmlib.chm_close(first)
        chmlib.chm_close(second)
