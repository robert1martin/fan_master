"""LZSS (Okumura, binary search tree) - 1:1 port of the vendor tool's LZSS.cs.

Pure python, no Home Assistant imports. The output is byte-identical to the
C# ``LZSS.Compress`` / ``LZSS.Decompress`` of the vendor diagnostic tool and is
accepted by the FBL's decompressor (RequestDownload dataFormat 0x10).

Deviation: ``compress(b"")`` returns ``b""`` (the C# code would emit one
spurious byte for empty input; the tool never compresses empty data).
"""

from __future__ import annotations

BUFFER_SIZE = 4096
DICTIONARY_SIZE = 18  # "F" - longest match
THRESHOLD = 2
_N = BUFFER_SIZE
_F = DICTIONARY_SIZE
_MASK = BUFFER_SIZE - 1


def _insert_node(
    r: int,
    text_buf: list[int],
    lchild: list[int],
    rchild: list[int],
    parent: list[int],
    match_position: int,
) -> tuple[int, int]:
    """Insert string at ``r``; returns ``(match_position, match_length)``."""
    cmp = 1
    p = _N + 1 + text_buf[r]
    rchild[r] = lchild[r] = _N
    match_length = 0
    while True:
        if cmp >= 0:
            if rchild[p] != _N:
                p = rchild[p]
            else:
                rchild[p] = r
                parent[r] = p
                return match_position, match_length
        elif lchild[p] != _N:
            p = lchild[p]
        else:
            lchild[p] = r
            parent[r] = p
            return match_position, match_length
        i = 1
        while i < _F:
            cmp = text_buf[r + i] - text_buf[p + i]
            if cmp != 0:
                break
            i += 1
        if i > match_length:
            match_position = p
            match_length = i
            if i >= _F:
                break
    parent[r] = parent[p]
    lchild[r] = lchild[p]
    rchild[r] = rchild[p]
    parent[lchild[p]] = r
    parent[rchild[p]] = r
    if rchild[parent[p]] == p:
        rchild[parent[p]] = r
    else:
        lchild[parent[p]] = r
    parent[p] = _N  # remove p
    return match_position, match_length


def _delete_node(
    p: int, lchild: list[int], rchild: list[int], parent: list[int]
) -> None:
    """Delete node ``p`` from the tree."""
    if parent[p] == _N:
        return  # not in tree
    if rchild[p] == _N:
        q = lchild[p]
    elif lchild[p] == _N:
        q = rchild[p]
    else:
        q = lchild[p]
        if rchild[q] != _N:
            while True:
                q = rchild[q]
                if rchild[q] == _N:
                    break
            rchild[parent[q]] = lchild[q]
            parent[lchild[q]] = parent[q]
            lchild[q] = lchild[p]
            parent[lchild[p]] = q
        rchild[q] = rchild[p]
        parent[rchild[p]] = q
    parent[q] = parent[p]
    if rchild[parent[p]] == p:
        rchild[parent[p]] = q
    else:
        lchild[parent[p]] = q
    parent[p] = _N


def compress(data: bytes) -> bytes:
    """LZSS-compress ``data`` exactly like the vendor tool."""
    if not data:
        return b""
    insert_node = _insert_node
    delete_node = _delete_node
    lchild = [0] * (_N + 1)
    rchild = [0] * (_N + 257)
    parent = [_N] * (_N + 1)
    text_buf = [32] * (_N + _F - 1)
    match_position = 0
    match_length = 0

    out = bytearray()
    count = len(data)
    code_buf = [0] * (THRESHOLD * 8 + 1)
    mask = 1
    code_buf_ptr = 1
    s = 0
    r = _N - _F
    input_idx = 0
    for k in range(_N + 1, _N + 257):
        rchild[k] = _N
    length = 0
    while length < _F and input_idx < count:
        text_buf[r + length] = data[input_idx]
        input_idx += 1
        length += 1
    for i in range(1, _F + 1):
        match_position, match_length = insert_node(
            r - i, text_buf, lchild, rchild, parent, match_position
        )
    match_position, match_length = insert_node(
        r, text_buf, lchild, rchild, parent, match_position
    )
    while True:
        if match_length > length:
            match_length = length
        if match_length <= THRESHOLD:
            match_length = 1  # not long enough, send one byte
            code_buf[0] |= mask
            code_buf[code_buf_ptr] = text_buf[r]
            code_buf_ptr += 1
        else:
            code_buf[code_buf_ptr] = match_position & 0xFF
            code_buf[code_buf_ptr + 1] = (
                ((match_position >> 4) & 0xF0) | (match_length - (THRESHOLD + 1))
            ) & 0xFF
            code_buf_ptr += 2
        mask = (mask << 1) & 0xFF
        if mask == 0:
            out += bytes(code_buf[:code_buf_ptr])
            code_buf = [0] * (THRESHOLD * 8 + 1)
            code_buf_ptr = mask = 1

        last_match_length = match_length
        i = 0
        while i < last_match_length and input_idx < count:
            delete_node(s, lchild, rchild, parent)
            c = data[input_idx]
            input_idx += 1
            text_buf[s] = c
            if s < _F - 1:
                text_buf[s + _N] = c
            s = (s + 1) & _MASK
            r = (r + 1) & _MASK
            match_position, match_length = insert_node(
                r, text_buf, lchild, rchild, parent, match_position
            )
            i += 1
        while i < last_match_length:
            i += 1
            delete_node(s, lchild, rchild, parent)
            s = (s + 1) & _MASK
            r = (r + 1) & _MASK
            length -= 1
            if length != 0:
                match_position, match_length = insert_node(
                    r, text_buf, lchild, rchild, parent, match_position
                )
        if length <= 0:
            break
    if code_buf_ptr > 1:  # send remaining code
        out += bytes(code_buf[:code_buf_ptr])
    return bytes(out)


def decompress(data: bytes) -> bytes:
    """LZSS-decompress ``data`` exactly like the vendor tool / FBL."""
    text_buf = [32] * (_N + _F - 1)
    count = len(data)
    idx = 0
    out = bytearray()
    r = _N - _F
    flags = 0
    while True:
        flags >>= 1
        if (flags & 0x100) == 0:
            if idx >= count:
                break
            flags = data[idx] | 0xFF00
            idx += 1
        if flags & 1:
            if idx >= count:
                break
            c = data[idx]
            idx += 1
            out.append(c)
            text_buf[r] = c
            r = (r + 1) & _MASK
        else:
            if idx + 1 >= count:
                break
            i = data[idx]
            j = data[idx + 1]
            idx += 2
            i |= (j & 0xF0) << 4
            j = (j & 0x0F) + THRESHOLD
            for k in range(j + 1):
                c = text_buf[(i + k) & _MASK]
                out.append(c)
                text_buf[r] = c
                r = (r + 1) & _MASK
    return bytes(out)
