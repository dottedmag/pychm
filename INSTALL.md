# Installing pychm

## Requirements

- Python 3.9 or later
- Rust 1.87 or later with Cargo
- The platform linker and SDK used by Rust

## Installation from source

```sh
python -m pip install .
```

To build a macOS wheel targeting both architectures, install both Rust
targets and use Maturin.

```sh
rustup target add aarch64-apple-darwin x86_64-apple-darwin
python -m pip install 'maturin>=1.9.4,<2'
maturin build --release --target universal2-apple-darwin
```
