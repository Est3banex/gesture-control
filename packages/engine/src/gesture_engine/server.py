"""Servidor del motor: la ventanilla por donde el agente habla con el motor.

/health responde si el motor está vivo. /ws es la llamada abierta por la que
llegan las fotos y salen los partes de estado; exige el token compartido.
"""

import logging
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, WebSocket, status
from pydantic import ValidationError

from gesture_core.framing import FrameDecodeError, decode_frame
from gesture_core.messages import Control, Status, agent_message_adapter

MODEL_PATH = Path(os.environ.get("GESTURE_MODEL_PATH", "/opt/models/hand_landmarker.task"))

log = logging.getLogger("gesture_engine")
app = FastAPI(title="gesture-engine")


@app.get("/health")
def health() -> dict[str, object]:
    """Pulso del motor: el agente y Docker lo consultan para saber si está vivo."""
    return {"status": "ok", "model_present": MODEL_PATH.is_file()}


def _token_valido(websocket: WebSocket) -> bool:
    """Compara el token recibido con el configurado, en tiempo constante."""
    esperado = os.environ.get("GESTURE_TOKEN", "")
    recibido = websocket.headers.get("authorization", "").removeprefix("Bearer ")
    # Sin token configurado no entra nadie: fallar cerrado
    return bool(esperado) and secrets.compare_digest(recibido.encode(), esperado.encode())


@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket) -> None:
    if not _token_valido(websocket):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await websocket.accept()

    while True:
        mensaje = await websocket.receive()
        if mensaje["type"] == "websocket.disconnect":
            break
        if mensaje.get("bytes") is not None:
            await _atender_foto(websocket, mensaje["bytes"])
        elif mensaje.get("text") is not None:
            _atender_control(mensaje["text"])


async def _atender_foto(websocket: WebSocket, data: bytes) -> None:
    try:
        header, _jpeg = decode_frame(data)
    except FrameDecodeError as exc:
        log.warning("foto descartada: %s", exc)
        return
    # Pieza 4: aquí entrará MediaPipe. Por ahora el motor nunca ve una mano.
    parte = Status(frame_id=header.frame_id, hand=False, armed=False, confidence=0.0)
    await websocket.send_text(parte.model_dump_json())


def _atender_control(texto: str) -> None:
    try:
        orden = agent_message_adapter.validate_json(texto)
    except ValidationError as exc:
        log.warning("orden rechazada: %s", exc)
        return
    if not isinstance(orden, Control):
        log.warning("las fotos deben llegar en binario, no como texto")
        return
    log.warning("orden recibida: %s", orden.cmd)  # hito 3: la máquina de estados la usará