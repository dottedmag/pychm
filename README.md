# PyCHM

PyCHM is a Python library to manipulate CHM files (Microsoft HTML Help).

This library supports Python 3.9+. It is in a maintenance mode and accepts only
security and bug fixes.

## Installation

```sh
pip install pychm
```

Building from source requires Rust 1.87 or later and its platform linker.

## API

The `chm` package contains four modules.

- `chm.chm` provides high-level support for CHM archives.
- `chm.extra` adds full-text search and encoding detection.
- `chm.chmlib` provides the low-level compatibility API for archive access.
- `chm._chmlib` is internal.

## Legal

This is a hobbyist project.

Please [mail us](mailto:ce@dottedmag.net) if you need help with CE mark.
