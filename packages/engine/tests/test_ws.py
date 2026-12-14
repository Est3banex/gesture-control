import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from gesture_core.framing import encode_frame
from gesture_core.messages import FrameHeader, Status, engine_message_adapter
from gesture_engine.server import app

TOKEN = "token-de-prueba"
FAKE_JPEG = b"\xff\xd8foto-falsa\xff\xd9"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("GESTURE_TOKEN", TOKEN)  # solo durante esta prueba
    return TestClient(app)


def _conectar(client: TestClient, token: str = TOKEN) -> WebSocketTestSession:
    return client.websocket_connect("/ws", headers={"Authorization": f"Bearer {token}"})


def _foto(frame_id: int) -> bytes:
    return encode_frame(FrameHeader(frame_id=frame_id, ts_ms=0, w=640, h=480), FAKE_JPEG)


def test_foto_valida_recibe_parte_de_estado(client: TestClient) -> None:
    with _conectar(client) as ws:
        ws.send_bytes(_foto(42))
        respuesta = engine_message_adapter.validate_json(ws.receive_text())
    assert isinstance(respuesta, Status)
    assert respuesta.frame_id == 42


def test_foto_corrupta_se_descarta_sin_colgar(client: TestClient) -> None:
    with _conectar(client) as ws:
        ws.send_bytes(b"basura")
        ws.send_bytes(_foto(7))
        respuesta = engine_message_adapter.validate_json(ws.receive_text())
    # La primera respuesta es la de la foto 7: la basura no generó ninguna
    assert respuesta.frame_id == 7


def test_token_incorrecto_es_rechazado(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect):
        with _conectar(client, token="otro"):
            pass


def test_sin_token_es_rechazado(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws"):
            pass


def test_motor_sin_token_configurado_no_deja_entrar_a_nadie(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GESTURE_TOKEN", raising=False)
    with pytest.raises(WebSocketDisconnect):
        with _conectar(TestClient(app), token=""):
            pass