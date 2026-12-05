"""Compatibility bindings backed by the PyO3 archive module."""

import operator
import os

from ._archive import Archive, EntryHandle


def _archive(handle):
    if not isinstance(handle, Archive):
        raise ValueError('Expected valid chmlib object')
    return handle


def _bytes(value):
    if not isinstance(value, bytes):
        raise TypeError('Expected bytes, got {}'.format(type(value).__name__))
    if b'\0' in value:
        raise ValueError('embedded null byte')
    return value


def chm_open(filename):
    return Archive.open(os.fsdecode(_bytes(filename)))


def chm_open_files(filenames):
    return Archive.open_files([os.fsdecode(_bytes(name)) for name in filenames])


def chm_close(handle):
    if isinstance(handle, Archive):
        handle.close()


def chm_set_param(handle, param_type, param_value):
    _archive(handle).set_param(param_type, param_value)


def chm_resolve_object(handle, path):
    return _archive(handle).resolve(_bytes(path))


def chm_retrieve_object(handle, entry, offset, length):
    offset = operator.index(offset) & ((1 << 64) - 1)
    if not isinstance(entry, EntryHandle):
        entry = _bytes(entry)
    return _archive(handle).read(entry, offset, length)


def _enumerate_entries(handle, prefix, what, enumerator, context):
    archive = _archive(handle)
    if not callable(enumerator):
        raise TypeError('A callable is expected for callback, got {!r}'.format(enumerator))

    def visit(info):
        return enumerator(handle, info, context)

    return archive.enumerate(prefix, what, visit)


def chm_enumerate(handle, what, enumerator, context):
    return _enumerate_entries(handle, None, what, enumerator, context)


def chm_enumerate_dir(handle, prefix, what, enumerator, context):
    return _enumerate_entries(handle, _bytes(prefix), what, enumerator, context)


def is_searchable(handle):
    return _archive(handle).is_searchable()


def search(handle, text, whole_words, titles_only, callback):
    if not callable(callback):
        raise TypeError('A callable is expected for callback, got {!r}'.format(callback))
    return _archive(handle).search(_bytes(text), whole_words, titles_only, callback)
