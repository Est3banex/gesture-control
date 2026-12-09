import pytest

from gesture_core.framing import FrameDecodeError, decode_frame, encode_frame
from gesture_core.messages import FrameHeader

# No hace falta una foto real: basta con bytes que empiecen con la firma JPEG.
# Incluye llaves y ceros a propósito: un separador fallaría con estos bytes.
FAKE_JPEG = b"\xff\xd8" + b'{"type": "trampa"}\x00\x00\x00\x05' + b"\xff\xd9"
HEADER = FrameHeader(frame_id=7, ts_ms=1000, w=640, h=480)


def test_ida_y_vuelta_conserva_etiqueta_y_foto() -> None:
    header, jpeg = decode_frame(encode_frame(HEADER, FAKE_JPEG))
    assert header == HEADER
    assert jpeg == FAKE_JPEG


def test_mensaje_truncado_falla() -> None:
    data = encode_frame(HEADER, FAKE_JPEG)
    with pytest.raises(FrameDecodeError):
        decode_frame(data[:10])  # cortado en medio de la etiqueta


def test_mensaje_demasiado_corto_falla() -> None:
    with pytest.raises(FrameDecodeError):
        decode_frame(b"\x00\x01")


def test_largo_absurdo_falla() -> None:
    with pytest.raises(FrameDecodeError):
        decode_frame(b"\xff\xff\xff\xff" + b"x" * 10)


def test_sin_foto_jpeg_falla() -> None:
    data = encode_frame(HEADER, FAKE_JPEG)
    sin_foto = data[: len(data) - len(FAKE_JPEG)]
    with pytest.raises(FrameDecodeError):
        decode_frame(sin_foto)


def test_etiqueta_invalida_falla_con_el_mismo_error() -> None:
    etiqueta = b'{"type": "frame", "v": 1, "frame_id": 1, "ts_ms": 0, "w": 640, "h": 480, "mode": "record"}'
    data = len(etiqueta).to_bytes(4, "big") + etiqueta + FAKE_JPEG
    with pytest.raises(FrameDecodeError):
        decode_frame(data)  # modo grabación sin label


def test_el_agente_no_empaqueta_algo_que_no_es_jpeg() -> None:
    with pytest.raises(ValueError):
        encode_frame(HEADER, b"PNG...")