import pytest
from pydantic import ValidationError

from gesture_core.messages import (
    Control,
    Event,
    FrameHeader,
    Status,
    agent_message_adapter,
    engine_message_adapter,
)

# Ejemplos copiados de ARQUITECTURA_v1.md, sección 3 (test de contrato)
EJEMPLO_EVENT = (
    '{"type": "event", "v": 1, "event_id": "12345:swipe_right", "frame_id": 12345, '
    '"gesture": "swipe_right", "confidence": 0.93, "action": "snap_right", "params": {}, "engine_ms": 21}'
)
EJEMPLO_STATUS = (
    '{"type": "status", "v": 1, "frame_id": 12346, "hand": true, "armed": true, '
    '"top": "palm", "confidence": 0.97}'
)


def test_ejemplos_de_la_arquitectura_son_validos() -> None:
    assert isinstance(engine_message_adapter.validate_json(EJEMPLO_EVENT), Event)
    assert isinstance(engine_message_adapter.validate_json(EJEMPLO_STATUS), Status)


def test_ida_y_vuelta_conserva_el_mensaje() -> None:
    original = Control(cmd="start_recording", label="palm")
    assert agent_message_adapter.validate_json(original.model_dump_json()) == original


def test_confianza_fuera_de_rango_falla() -> None:
    with pytest.raises(ValidationError):
        Status(frame_id=1, hand=True, armed=False, confidence=1.5)


def test_version_desconocida_falla() -> None:
    with pytest.raises(ValidationError):
        agent_message_adapter.validate_json('{"type": "control", "v": 2, "cmd": "pause"}')


def test_campo_extra_falla() -> None:
    with pytest.raises(ValidationError):
        agent_message_adapter.validate_json('{"type": "control", "v": 1, "cmd": "pause", "x": 1}')


def test_grabar_sin_etiqueta_falla() -> None:
    with pytest.raises(ValidationError):
        FrameHeader(frame_id=1, ts_ms=0, w=640, h=480, mode="record")


def test_el_motor_rechaza_mensajes_del_motor() -> None:
    with pytest.raises(ValidationError):
        agent_message_adapter.validate_json(EJEMPLO_EVENT)