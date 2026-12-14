"""Servidor del motor: la ventanilla por donde el agente habla con el motor.

Existe separado del reconocimiento de gestos para poder comprobar que el
contenedor arranca y responde antes de que haya ningún modelo funcionando.
"""

import os
from pathlib import Path

from fastapi import FastAPI

MODEL_PATH = Path(os.environ.get("GESTURE_MODEL_PATH", "/opt/models/hand_landmarker.task"))

app = FastAPI(title="gesture-engine")


@app.get("/health")
def health() -> dict[str, object]:
    """Pulso del motor: el agente y Docker lo consultan para saber si está vivo."""
    return {"status": "ok", "model_present": MODEL_PATH.is_file()}