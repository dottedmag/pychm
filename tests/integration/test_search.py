import struct

import chm.chm as sut
from chm import _chmlib

def test_search():
    f = sut.CHMFile()
    f.LoadCHM("tests/integration/example.chm")

    (partial, results) = f.Search(b'page')

    assert partial == 1
    assert len(results) == 1
    assert results[b'Untitled in index'] == b'page 2.html'

    f.CloseCHM()

def test_search_modes():
    f = sut.CHMFile()
    assert f.LoadCHM("tests/integration/combined.chm") == 1
    try:
        assert f.Search(b'HE', wholewords=1) == (0, {})
        assert f.Search(b'HE') == (1, {b'Untitled': b'Untitled1.htm'})
        assert f.Search(b'hello', titleonly=1) == (0, {})
        assert f.Search(b'TWO', wholewords=1, titleonly=1) == (
            1, {b'Two': b'Untitled2.htm'}
        )
    finally:
        f.CloseCHM()

def _write_stored_chm(path, files):
    def encint(value):
        digits = [value & 0x7f]
        while value >= 128:
            value >>= 7
            digits.append(0x80 | (value & 0x7f))
        return bytes(reversed(digits))

    content = bytearray()
    listing = bytearray()
    for name, data in files.items():
        listing += encint(len(name)) + name + b'\0'
        listing += encint(len(content)) + encint(len(data))
        content += data

    page = bytearray(0x1000)
    end = 0x14 + len(listing)
    struct.pack_into('<4sIIII', page, 0, b'PMGL', len(page) - end, 0, 0xffffffff, 0xffffffff)
    page[0x14:end] = listing
    struct.pack_into('<H', page, len(page) - 2, len(files))

    directory = bytearray(0x54)
    struct.pack_into('<4sII', directory, 0, b'ITSP', 1, len(directory))
    struct.pack_into('<I', directory, 0x10, len(page))
    struct.pack_into('<I', directory, 0x2c, 1)

    header = bytearray(0x60)
    directory_size = len(directory) + len(page)
    struct.pack_into('<4sII', header, 0, b'ITSF', 3, len(header))
    struct.pack_into('<QQQ', header, 0x48, len(header), directory_size,
                     len(header) + directory_size)
    path.write_bytes(header + directory + page + content)


def test_search_across_index_leaves(tmp_path):
    size = 64

    def node(header, entries):
        used = len(header) + 2 + len(entries)
        return header + struct.pack('<H', size - used) + entries + bytes(size - used)

    def branch(word, child):
        return bytes([len(word) + 1, 0]) + word + struct.pack('<IH', child, 0)

    def leaf(word, posting):
        return (bytes([len(word) + 1, 0]) + word + b'\x01\x01'
                + struct.pack('<IH', posting, 0) + b'\x01')

    header = bytearray(size)
    struct.pack_into('<4sII', header, 0, b'\0\0\x28\0', 2, size)
    struct.pack_into('<IH', header, 0x14, size, 2)
    header[0x1e:0x24] = b'\x02\0' * 3
    struct.pack_into('<I', header, 0x2e, size)
    first_title = b'First\0'
    first_url = bytes(8) + b'first.html\0'
    files = {
        b'/$FIftiMain': (
            bytes(header) + node(b'', branch(b'apple', 2 * size)
                                  + branch(b'azure', 3 * size))
            + node(struct.pack('<IH', 3 * size, 0), leaf(b'apple', 4 * size))
            + node(struct.pack('<IH', 0, 0), leaf(b'azure', 4 * size + 1))
            + b'\0\x80'
        ),
        b'/#TOPICS': bytes(16) + struct.pack('<IIII', 0, len(first_title), 12, 0),
        b'/#STRINGS': first_title + b'Second\0',
        b'/#URLTBL': bytes(12) + struct.pack('<III', 0, 0, len(first_url)),
        b'/#URLSTR': first_url + bytes(8) + b'second.html\0',
    }
    filename = tmp_path / 'indexed.chm'
    _write_stored_chm(filename, files)
    f = sut.CHMFile()
    assert f.LoadCHM(str(filename)) == 1
    try:
        hits = []
        assert _chmlib.search(f.file, b'A', False, False,
                              lambda title, url: hits.append((title, url))) == 1
        assert hits == [(b'First', b'first.html'), (b'Second', b'second.html')]
    finally:
        f.CloseCHM()


def test_sitemap_in_companion_with_project_metadata(tmp_path):
    main = tmp_path / 'manual.chm'
    companion = tmp_path / 'manual.chi'
    font = b'Arial, 10, 0\0'
    stem = b'manual\0'
    system = (struct.pack('<IHH', 3, 6, len(stem)) + stem
              + struct.pack('<HH', 16, len(font)) + font)
    _write_stored_chm(main, {b'/#SYSTEM': system})
    _write_stored_chm(companion, {b'/manual.hhc': b'<ul></ul>'})

    collection = sut.CHMCollection()
    assert collection.LoadFiles(main, companion) == 1
    try:
        assert collection.GetTopicsTree() == b'<ul></ul>'
        assert collection.encoding == font[:-1]
        assert collection.GetEncoding() == b'iso8859_1'
    finally:
        collection.CloseFiles()


def test_collection_uses_last_recognized_charset(tmp_path):
    paths = []
    for charset in (0, 255, 130):
        path = tmp_path / f'{charset}.chm'
        font = b'Arial, 10, %d\0' % charset
        system = struct.pack('<IHH', 3, 16, len(font)) + font
        _write_stored_chm(path, {b'/#SYSTEM': system})
        paths.append(path)

    collection = sut.CHMCollection()
    try:
        assert collection.LoadFiles(paths[0], paths[2]) == 1
        assert collection.GetEncoding() == b'iso8859_1'
        assert collection.LoadFiles(*paths) == 1
        assert collection.GetEncoding() == b'cp437'
    finally:
        collection.CloseFiles()


def test_search_closed():
    f = sut.CHMFile()
    assert f.Search(b'hello') == None

def test_search_none():
    f = sut.CHMFile()
    assert f.Search(None) == None

def test_search_empty():
    f = sut.CHMFile()
    assert f.Search(b'') == None
