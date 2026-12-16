"""Minimal NIfTI-1 reader (numpy only): enough to load RESECT .nii.gz volumes with their world affine."""
import gzip
import pathlib
import struct

import numpy as np

_DTYPES = {2: np.uint8, 4: np.int16, 8: np.int32, 16: np.float32, 64: np.float64, 256: np.int8,
           512: np.uint16, 768: np.uint32}


def load(path: str | pathlib.Path) -> tuple[np.ndarray, np.ndarray, dict]:
    """Return (volume indexed [i, j, k], 4x4 voxel->world affine in mm, header info)."""
    raw = pathlib.Path(path).read_bytes()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    endian = "<" if struct.unpack("<i", raw[:4])[0] == 348 else ">"
    dim = struct.unpack(endian + "8h", raw[40:56])
    datatype, = struct.unpack(endian + "h", raw[70:72])
    pixdim = struct.unpack(endian + "8f", raw[76:108])
    vox_offset, = struct.unpack(endian + "f", raw[108:112])
    slope, inter = struct.unpack(endian + "2f", raw[112:120])
    qform_code, sform_code = struct.unpack(endian + "2h", raw[252:256])
    shape = tuple(int(d) for d in dim[1:1 + dim[0]])[:3]
    dt = np.dtype(_DTYPES[datatype]).newbyteorder(endian)
    n = int(np.prod(shape))
    vol = np.frombuffer(raw, dtype=dt, count=n, offset=int(vox_offset)).reshape(shape, order="F")
    vol = vol.astype(np.float32)
    if slope not in (0.0, 1.0) and np.isfinite(slope):
        vol = vol * slope + inter
    if sform_code > 0:
        srow = np.array(struct.unpack(endian + "12f", raw[280:328]), dtype=float).reshape(3, 4)
        aff = np.vstack([srow, [0, 0, 0, 1]])
    else:  # qform quaternion
        b, c, d = struct.unpack(endian + "3f", raw[256:268])
        qx, qy, qz = struct.unpack(endian + "3f", raw[268:280])
        a = np.sqrt(max(0.0, 1 - b * b - c * c - d * d))
        R = np.array([[a*a+b*b-c*c-d*d, 2*(b*c-a*d), 2*(b*d+a*c)],
                      [2*(b*c+a*d), a*a+c*c-b*b-d*d, 2*(c*d-a*b)],
                      [2*(b*d-a*c), 2*(c*d+a*b), a*a+d*d-c*c-b*b]])
        qfac = pixdim[0] if pixdim[0] in (-1.0, 1.0) else 1.0
        aff = np.eye(4)
        aff[:3, :3] = R * np.array([pixdim[1], pixdim[2], pixdim[3] * qfac])
        aff[:3, 3] = [qx, qy, qz]
    return vol, aff, {"shape": shape, "spacing": pixdim[1:4], "datatype": datatype,
                      "sform_code": sform_code, "qform_code": qform_code}


def world_to_voxel(aff: np.ndarray, pts: np.ndarray) -> np.ndarray:
    pts = np.atleast_2d(pts)
    return (np.linalg.inv(aff) @ np.c_[pts, np.ones(len(pts))].T).T[:, :3]
