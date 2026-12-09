"""Empaqueta y desempaqueta el mensaje de foto: etiqueta JSON + JPEG en un solo envío.

Vive en core porque agente (empaqueta) y motor (desempaqueta) deben usar
exactamente la misma regla; si difieren en un byte, la foto o la etiqueta se corrompen.

Formato: [4 bytes: largo N de la etiqueta][N bytes: etiqueta JSON][resto: JPEG]
"""

import struct

from pydantic import ValidationError

from gesture_core.messages import FrameHeader

_LENGTH = struct.Struct(">I")   # entero sin signo de 4 bytes, orden de red (big-endian)
MAX_HEADER_BYTES = 4096          # una etiqueta real mide ~150 bytes; más indica datos corruptos
JPEG_SIGNATURE = b"\xff\xd8"     # todo JPEG empieza con estos dos bytes


class FrameDecodeError(ValueError):
    """El sobre recibido no se puede abrir: se descarta la foto."""


def encode_frame(header: FrameHeader, jpeg: bytes) -> bytes:
    """Agente: grapa la etiqueta y la foto en un solo mensaje binario."""
    if not jpeg.startswith(JPEG_SIGNATURE):
        raise ValueError("jpeg no es una imagen JPEG")
    header_bytes = header.model_dump_json().encode("utf-8")
    return _LENGTH.pack(len(header_bytes)) + header_bytes + jpeg


def decode_frame(data: bytes) -> tuple[FrameHeader, bytes]:
    """Motor: separa y valida la etiqueta y la foto."""
    if len(data) < _LENGTH.size:
        raise FrameDecodeError("mensaje demasiado corto para contener el largo")

    (header_len,) = _LENGTH.unpack_from(data, 0)
    if header_len > MAX_HEADER_BYTES:
        raise FrameDecodeError(f"etiqueta de {header_len} bytes supera el máximo")

    start, end = _LENGTH.size, _LENGTH.size + header_len
    if end > len(data):
        raise FrameDecodeError("el mensaje termina antes que la etiqueta")

    try:
        header = FrameHeader.model_validate_json(data[start:end])
    except ValidationError as exc:
        raise FrameDecodeError(f"etiqueta inválida: {exc}") from exc

    jpeg = data[end:]
    if not jpeg.startswith(JPEG_SIGNATURE):
        raise FrameDecodeError("lo que sigue a la etiqueta no es un JPEG")
    return header, jpeg