use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom};
use std::os::raw::c_long;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

use chm_rs::{Chm, Entry, EntryId, EntryPathBuf, EntryReader, SearchMode};
use pyo3::exceptions::{PyOverflowError, PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyInt};

const NORMAL: i32 = 1;
const META: i32 = 2;
const SPECIAL: i32 = 4;
const FILES: i32 = 8;
const DIRS: i32 = 16;

type UnitInfo<'py> = (Option<u64>, u64, Option<i32>, i32, Bound<'py, PyBytes>);
type ResolvedEntry<'py> = (UnitInfo<'py>, EntryHandle);

#[pyclass(frozen, module = "chm._archive")]
struct EntryHandle {
    id: EntryId,
}

#[pyclass(frozen, module = "chm._archive")]
struct Archive {
    inner: Mutex<Option<Arc<Chm>>>,
}

#[pyclass(frozen, get_all, module = "chm._archive")]
struct ArchiveInfo {
    title: Option<Vec<u8>>,
    home: Option<Vec<u8>>,
    topics: Option<Vec<u8>>,
    index: Option<Vec<u8>>,
    default_font: Option<Vec<u8>>,
    charset: Option<u8>,
    lcid: Option<u32>,
    locale_name: Option<&'static str>,
    has_window: bool,
}

impl Archive {
    fn new(archive: Chm) -> Self {
        Self {
            inner: Mutex::new(Some(Arc::new(archive))),
        }
    }

    fn acquire(&self) -> PyResult<Arc<Chm>> {
        // An operation keeps its archive alive if a callback or another
        // thread closes the Python handle while it is running.
        self.inner
            .lock()
            .map_err(|_| PyRuntimeError::new_err("CHM handle lock poisoned"))?
            .clone()
            .ok_or_else(|| PyRuntimeError::new_err("chmlib object is closed"))
    }
}

#[pymethods]
impl Archive {
    #[staticmethod]
    fn open(py: Python<'_>, filename: PathBuf) -> Option<Self> {
        py.detach(|| Chm::open(filename)).ok().map(Self::new)
    }

    #[staticmethod]
    fn open_files(py: Python<'_>, filenames: Vec<PathBuf>) -> Option<Self> {
        py.detach(|| Chm::open_files(filenames)).ok().map(Self::new)
    }

    fn metadata(&self, py: Python<'_>) -> PyResult<ArchiveInfo> {
        let archive = self.acquire()?;
        let metadata = py.detach(|| archive.metadata())?;
        Ok(ArchiveInfo {
            charset: metadata.charset(),
            locale_name: metadata.locale_name(),
            title: metadata.title,
            home: metadata.default_topic,
            topics: metadata.table_of_contents.map(EntryPathBuf::into_bytes),
            index: metadata.index.map(EntryPathBuf::into_bytes),
            default_font: metadata.default_font,
            lcid: metadata.lcid,
            has_window: metadata.default_window.is_some(),
        })
    }

    fn close(&self) -> PyResult<()> {
        self.inner
            .lock()
            .map_err(|_| PyRuntimeError::new_err("CHM handle lock poisoned"))?
            .take();
        Ok(())
    }

    fn set_param(&self, param_type: i32, param_value: i32) -> PyResult<()> {
        let _archive = self.acquire()?;
        if param_type != 0 {
            return Err(PyValueError::new_err(format!(
                "Expected CHM_PARAM_MAX_BLOCKS_CACHED (0), got {param_type}"
            )));
        }
        if param_value < 0 {
            return Err(PyValueError::new_err(format!(
                "Expected value 0..2147483647, got {param_value}"
            )));
        }
        // chm-rs manages its own cache.
        Ok(())
    }

    fn resolve<'py>(
        &self,
        py: Python<'py>,
        path: &Bound<'_, PyBytes>,
    ) -> PyResult<Option<ResolvedEntry<'py>>> {
        let archive = self.acquire()?;
        Ok(archive
            .entry(path.as_bytes())
            .map(|entry| resolved_entry(py, &entry, entry_flags(&entry))))
    }

    fn read<'py>(
        &self,
        py: Python<'py>,
        target: &Bound<'_, PyAny>,
        offset: u64,
        length: i64,
    ) -> PyResult<Option<Bound<'py, PyBytes>>> {
        let archive = self.acquire()?;
        if length < 0 {
            return Err(PyValueError::new_err(format!(
                "Expected non-negative object length, got {length}"
            )));
        }
        let entry = if let Ok(handle) = target.cast::<EntryHandle>() {
            archive
                .entry_by_id(&handle.get().id)
                .ok_or_else(|| PyValueError::new_err("CHM entry belongs to another archive"))?
        } else {
            let path = target.cast::<PyBytes>()?;
            let Some(entry) = archive.entry(path.as_bytes()) else {
                return Ok(None);
            };
            entry
        };
        read_range(
            py,
            archive.open_entry(&entry),
            entry.len(),
            offset,
            length as u64,
        )
    }

    fn is_searchable(&self, py: Python<'_>) -> PyResult<bool> {
        let archive = self.acquire()?;
        Ok(py
            .detach(|| archive.search(b"", SearchMode::Exact, false))
            .ok()
            .flatten()
            .is_some())
    }

    fn search(
        &self,
        py: Python<'_>,
        text: &Bound<'_, PyBytes>,
        whole_words: i32,
        titles_only: i32,
        callback: &Bound<'_, PyAny>,
    ) -> PyResult<i32> {
        let archive = self.acquire()?;
        let text = text.as_bytes();
        let mode = if whole_words == 0 {
            SearchMode::Prefix
        } else {
            SearchMode::Exact
        };
        let Ok(Some(hits)) = py.detach(|| archive.search(text, mode, titles_only != 0)) else {
            return Ok(0);
        };
        let found = !hits.is_empty();
        for hit in hits {
            let title = hit.title.as_deref().unwrap_or(b"Untitled in index");
            callback.call1((PyBytes::new(py, title), PyBytes::new(py, &hit.url)))?;
        }
        Ok(i32::from(found))
    }

    #[pyo3(signature = (prefix, what, callback))]
    fn enumerate(
        &self,
        py: Python<'_>,
        prefix: Option<&Bound<'_, PyBytes>>,
        what: i32,
        callback: &Bound<'_, PyAny>,
    ) -> PyResult<i32> {
        let archive = self.acquire()?;
        let root = archive.root_entry();
        let Some(prefix) = prefix else {
            return enumerate(py, root.children_tree(), what, callback);
        };
        let prefix = prefix.as_bytes();
        if prefix.is_empty() {
            let children = root.children().into_iter().flatten();
            return enumerate(py, std::iter::once(root).chain(children), what, callback);
        }
        let mut path = prefix.to_vec();
        if !path.ends_with(b"/") {
            path.push(b'/');
        }
        let Some(children) = archive.entry(&path).and_then(|entry| entry.children()) else {
            return Ok(1);
        };
        let children =
            children.filter(|entry| path != b"/" || entry.path().as_bytes().starts_with(b"/"));
        enumerate(py, children, what, callback)
    }
}

fn read_range<'py>(
    py: Python<'py>,
    reader: io::Result<EntryReader<'_, File>>,
    entry_length: u64,
    offset: u64,
    length: u64,
) -> PyResult<Option<Bound<'py, PyBytes>>> {
    let length = length.min(entry_length.saturating_sub(offset));
    if length == 0 {
        return Ok(None);
    }
    if length > isize::MAX as u64 {
        return Err(PyOverflowError::new_err("CHM read is too large"));
    }

    let Ok(mut reader) = reader else {
        return Ok(None);
    };
    if reader.seek(SeekFrom::Start(offset)).is_err() {
        return Ok(None);
    }

    let length = length as usize;
    let mut total = 0;
    let bytes = PyBytes::new_with(py, length, |buffer| {
        py.detach(|| {
            while total < buffer.len() {
                match reader.read(&mut buffer[total..]) {
                    Ok(0) | Err(_) => break,
                    Ok(read) => total += read,
                }
            }
        });
        Ok(())
    })?;
    if total == 0 {
        Ok(None)
    } else if total == length {
        Ok(Some(bytes))
    } else {
        Ok(Some(PyBytes::new(py, &bytes.as_bytes()[..total])))
    }
}

fn entry_flags(entry: &Entry<'_>) -> i32 {
    let category = match entry.path().as_bytes() {
        [b'/', b'#' | b'$', ..] => SPECIAL,
        [b'/', ..] => NORMAL,
        _ => META,
    };
    category | if entry.is_dir() { DIRS } else { FILES }
}

fn resolved_entry<'py>(py: Python<'py>, entry: &Entry<'_>, flags: i32) -> ResolvedEntry<'py> {
    let info = (
        None,
        entry.len(),
        None,
        flags,
        PyBytes::new(py, entry.path().as_bytes()),
    );
    (info, EntryHandle { id: entry.id() })
}

fn enumerate<'a>(
    py: Python<'_>,
    listing: impl Iterator<Item = Entry<'a>>,
    what: i32,
    callback: &Bound<'_, PyAny>,
) -> PyResult<i32> {
    let categories = what & (NORMAL | META | SPECIAL);
    let kinds = what & 0xf8;
    for entry in listing {
        let flags = entry_flags(&entry);
        if flags & categories == 0 || (kinds != 0 && flags & kinds == 0) {
            continue;
        }
        let result = callback.call1((resolved_entry(py, &entry, flags),))?;
        if result.is_none() {
            continue;
        }
        if !result.is_instance_of::<PyInt>() {
            return Err(PyRuntimeError::new_err(format!(
                "chm_enumerate callback is expected to return integer or None, returned {}",
                result.repr()?
            )));
        }
        match result.extract::<c_long>()? as i32 {
            0 => return Ok(0),
            2 => return Ok(1),
            _ => (),
        }
    }
    Ok(1)
}

#[pymodule]
fn _archive(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<Archive>()?;
    module.add_class::<ArchiveInfo>()?;
    module.add_class::<EntryHandle>()
}
