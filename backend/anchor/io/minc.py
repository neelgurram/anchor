"""Minimal MINC1 reader (scipy.io.netcdf_file): volume + voxel->world affine, as nifti.load returns.

MINC1 files are NetCDF-classic. MINC2 files are HDF5 and are refused with a clear error
(reading them would need h5py, which is not installed).
"""
from __future__ import annotations

import pathlib

import numpy as np

_SPACES = ("xspace", "yspace", "zspace")


def load(path: str | pathlib.Path) -> tuple[np.ndarray, np.ndarray, dict]:
    path = pathlib.Path(path)
    head = path.open("rb").read(8)
    if head.startswith(b"\x89HDF"):
        return _load_minc2(path)
    if not head.startswith(b"CDF"):
        raise ValueError(f"{path.name} is not a MINC1/NetCDF file")
    from scipy.io import netcdf_file
    with netcdf_file(str(path), "r", mmap=False) as f:
        img = f.variables["image"]
        dims = list(img.dimensions)                       # e.g. ("zspace", "yspace", "xspace")
        data = np.array(img.data)
        sign = getattr(img, "signtype", b"")
        sign = sign.decode() if isinstance(sign, bytes) else str(sign)
        if sign.strip("\x00") == "unsigned" and np.issubdtype(data.dtype, np.signedinteger):
            data = data.view(np.dtype(data.dtype.str.replace("i", "u")))   # NetCDF has no unsigned types
        raw = data.astype(np.float64)
        # real value = (stored - vmin) / (vmax - vmin) * (imax - imin) + imin, per slice
        vr = getattr(img, "valid_range", None)
        if vr is None:
            info = np.iinfo(data.dtype) if np.issubdtype(data.dtype, np.integer) else None
            vr = (info.min, info.max) if info else (raw.min(), raw.max())
        vmin, vmax = float(vr[0]), float(vr[1])
        if "image-min" in f.variables and "image-max" in f.variables:
            imin = np.array(f.variables["image-min"].data, dtype=np.float64)
            imax = np.array(f.variables["image-max"].data, dtype=np.float64)
            nd = imin.ndim
            shape = imin.shape + (1,) * (raw.ndim - nd)
            vol = (raw - vmin) / max(vmax - vmin, 1e-12) * (imax - imin).reshape(shape) + imin.reshape(shape)
        else:
            vol = raw
        # reorder to (x, y, z)
        order = [dims.index(s) for s in _SPACES]
        vol = np.transpose(vol, order).astype(np.float32)
        step, start, cos = [], [], []
        for s in _SPACES:
            v = f.variables[s]
            step.append(float(getattr(v, "step", 1.0)))
            start.append(float(getattr(v, "start", 0.0)))
            dc = getattr(v, "direction_cosines", None)
            cos.append(np.array(dc, float) if dc is not None else np.eye(3)[_SPACES.index(s)])
    C = np.stack(cos, axis=1)                             # columns = direction cosines of x, y, z axes
    aff = np.eye(4)
    aff[:3, :3] = C * np.array(step)
    aff[:3, 3] = C @ np.array(start)
    return vol, aff, {"shape": vol.shape, "spacing": tuple(abs(s) for s in step), "format": "MINC1"}


def _load_minc2(path: pathlib.Path) -> tuple[np.ndarray, np.ndarray, dict]:
    """MINC2 = HDF5: /minc-2.0/image/0/image plus /minc-2.0/dimensions/{x,y,z}space."""
    try:
        import h5py
    except ImportError as e:
        raise NotImplementedError(f"{path.name} is MINC2 (HDF5); reading it needs h5py") from e
    with h5py.File(path, "r") as f:
        root = f["minc-2.0"]
        ds = root["image/0/image"]
        dims = ds.attrs.get("dimorder", b"zspace,yspace,xspace")
        dims = (dims.decode() if isinstance(dims, bytes) else str(dims)).split(",")
        data = ds[()]
        raw = data.astype(np.float64)
        vr = ds.attrs.get("valid_range", None)
        if vr is None:
            vr = (np.iinfo(data.dtype).min, np.iinfo(data.dtype).max) if np.issubdtype(data.dtype, np.integer) \
                else (raw.min(), raw.max())
        vmin, vmax = float(vr[0]), float(vr[1])
        if "image-min" in root["image/0"] and "image-max" in root["image/0"] and np.issubdtype(data.dtype, np.integer):
            imin = np.array(root["image/0/image-min"][()], dtype=np.float64)
            imax = np.array(root["image/0/image-max"][()], dtype=np.float64)
            shape = imin.shape + (1,) * (raw.ndim - imin.ndim)
            vol = (raw - vmin) / max(vmax - vmin, 1e-12) * (imax - imin).reshape(shape) + imin.reshape(shape)
        else:
            vol = raw                                    # float images are stored as real values
        vol = np.transpose(vol, [dims.index(s) for s in _SPACES]).astype(np.float32)
        step, start, cos = [], [], []
        for s in _SPACES:
            a = root["dimensions"][s].attrs
            step.append(float(np.ravel(a.get("step", [1.0]))[0]))
            start.append(float(np.ravel(a.get("start", [0.0]))[0]))
            dc = a.get("direction_cosines", None)
            cos.append(np.array(dc, float) if dc is not None else np.eye(3)[_SPACES.index(s)])
    C = np.stack(cos, axis=1)
    aff = np.eye(4)
    aff[:3, :3] = C * np.array(step)
    aff[:3, 3] = C @ np.array(start)
    return vol, aff, {"shape": vol.shape, "spacing": tuple(abs(s) for s in step), "format": "MINC2"}
