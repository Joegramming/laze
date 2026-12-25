# Licenses in the packaged Laze

`scripts/licenses.py` puts these in `_internal/licenses` beside `Laze.exe`, with the
license of every Python and JavaScript package it finds in the build.

`python-3.14.6` covers the libraries inside that version of Python that Python's own
license file leaves out. They come from the
[CPython source](https://github.com/python/cpython/tree/v3.14.6) and the
[libraries it is built with](https://github.com/python/cpython-source-deps). A new
Python version needs a new folder.
