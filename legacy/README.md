# Legacy code index

The runnable Python modules stay in `scripts/`. Each name under `legacy/collection`, `legacy/estimation`, and `legacy/language` is a symlink to that file.

They were not moved. `Path(__file__).resolve().parents[1]` is the repository root, and the DGX packager reads `scripts/<name>.py` and ships those bytes. Moving the files would point `ROOT` at `legacy/` and would put wrapper text into the upload zip.

Import them as before, with `scripts/` on `sys.path`. The symlinks are a map, not a second copy.
