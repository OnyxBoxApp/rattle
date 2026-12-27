# SPDX-License-Identifier: Apache-2.0


def pack(data, level=6):
    """Compresses `data` in the zlib format. Levels go from 0 to 10."""
    out = bytearray(compress_bound(memoryview(data).nbytes))
    return bytes(memoryview(out)[:compress(data, level, out)])


def unpack(stream, limit=None):
    """Decompresses all of `stream`. It raises Invalid if that isn't a whole stream, and ValueError if the data is longer than `limit`."""
    stream = bytes(stream)
    most = 1032 * len(stream)  # no stream holds more
    top = most if limit is None else min(most, limit)
    size = min(top, max(4 * len(stream), 1024))
    while True:
        out = bytearray(size)
        try:
            return bytes(memoryview(out)[:decompress(stream, out)])
        except TooSmall:
            if size == most:
                raise Invalid("decompress()") from None
            if size == top:
                raise ValueError("the data is longer than %d bytes, or the stream is invalid" % limit) from None
        size = min(top, 4 * size)
