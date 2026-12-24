from decimal import Decimal
from pathlib import Path

import pytest

from api.jsonio import MAX_BYTES, MAX_DEPTH, decode_document, read_document


def test_exact_numeric_decoding() -> None:
    result = decode_document(b'{"integer":1.0,"fraction":1.00000000000000000001}')
    assert result == {"integer": 1, "fraction": Decimal("1.00000000000000000001")}
    assert decode_document(b"1e12") == 10**12
    assert decode_document(b"-1e12") == -(10**12)


@pytest.mark.parametrize(
    "payload",
    [
        b'{"name":1,"name":2}',
        b'{"nested":{"kind":1,"kind":2}}',
        b"NaN",
        b"Infinity",
        b"-Infinity",
        b"1e13",
        b"1e999999999",
        b"1" * 65,
        b'"\xff"',
        b"{",
        b'{"trailing":1} garbage',
        b"\xef\xbb\xbf{}",
        b"[" * 2000 + b"]" * 2000,
    ],
)
def test_invalid_input(payload: bytes) -> None:
    with pytest.raises(ValueError):
        decode_document(payload)


def test_byte_limit_and_read_only_path(tmp_path: Path) -> None:
    payload = b'"' + b"a" * (MAX_BYTES - 2) + b'"'
    assert len(str(decode_document(payload))) == MAX_BYTES - 2
    with pytest.raises(ValueError):
        decode_document(payload + b" ")
    source = tmp_path / "request with spaces.json"
    source.write_bytes(b'{"fixture":true}')
    assert read_document(source) == {"fixture": True}
    assert source.read_bytes() == b'{"fixture":true}'
    assert list(tmp_path.iterdir()) == [source]
    source.write_bytes(b" " * (MAX_BYTES + 1))
    with pytest.raises(ValueError):
        read_document(source)
    with pytest.raises(OSError):
        read_document(tmp_path / "missing.json")


def test_container_depth_boundary() -> None:
    assert decode_document(b"[" * MAX_DEPTH + b"0" + b"]" * MAX_DEPTH) is not None
    with pytest.raises(ValueError):
        decode_document(b"[" * (MAX_DEPTH + 1) + b"0" + b"]" * (MAX_DEPTH + 1))
