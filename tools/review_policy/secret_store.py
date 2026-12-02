"""Encrypt a dedicated bot token with the current Windows user's DPAPI key."""
import argparse
import ctypes
import os
from pathlib import Path
import sys


def protect(raw):
    if os.name != 'nt':
        raise RuntimeError('Windows DPAPI is required')
    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise RuntimeError('Unable to protect the bot token')
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.windll.kernel32.LocalFree(target.data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output')
    args = parser.parse_args()
    raw = sys.stdin.buffer.read().strip()
    if not raw:
        raise RuntimeError('No token supplied on stdin')
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(protect(raw))
    print('Encrypted the bot token for the current Windows account')
