"""Contrato de mensajes v1 entre el agente (Windows) y el motor (Docker).

Vive en core porque ambos lados deben validar exactamente lo mismo: si cada
uno tuviera su propia definición, un cambio en un lado rompería el otro sin error.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator


class _Message(BaseModel):
    # extra="forbid": un campo desconocido es un error, no se ignora en silencio.
    # frozen=True: un mensaje recibido no se modifica.
    model_config = ConfigDict(extra="forbid", frozen=True)

    v: Literal[1] = 1  # versión del contrato; v=2 se rechaza hasta soportarla


# ---------- agente -> motor ----------

class FrameHeader(_Message):
    """Cabecera que viaja delante del JPEG de cada frame."""

    type: Literal["frame"] = "frame"
    frame_id: int = Field(ge=0)
    ts_ms: int = Field(ge=0)
    w: int = Field(gt=0)
    h: int = Field(gt=0)
    mode: Literal["run", "record"] = "run"
    label: str | None = None

    @model_validator(mode="after")
    def _label_solo_al_grabar(self) -> "FrameHeader":
        if (self.mode == "record") != (self.label is not None):
            raise ValueError("label es obligatorio con mode='record' y no se permite con mode='run'")
        return self


class Control(_Message):
    type: Literal["control"] = "control"
    cmd: Literal["start_recording", "stop_recording", "pause", "resume"]
    label: str | None = None

    @model_validator(mode="after")
    def _label_al_iniciar_grabacion(self) -> "Control":
        if self.cmd == "start_recording" and not self.label:
            raise ValueError("start_recording necesita label")
        return self


# ---------- motor -> agente ----------

class Event(_Message):
    """El motor decidió una acción. El agente la ejecuta si está en su catálogo."""

    type: Literal["event"] = "event"
    event_id: str
    frame_id: int = Field(ge=0)
    gesture: str
    confidence: float = Field(ge=0.0, le=1.0)
    action: str
    params: dict[str, Any] = Field(default_factory=dict)
    engine_ms: float = Field(ge=0)


class Status(_Message):
    """Estado por frame procesado, para el overlay y la bandeja."""

    type: Literal["status"] = "status"
    frame_id: int = Field(ge=0)
    hand: bool
    armed: bool
    top: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


# Una unión por dirección: el motor nunca acepta un Event como entrada, ni el agente un Control.
AgentMessage = Annotated[FrameHeader | Control, Field(discriminator="type")]
EngineMessage = Annotated[Event | Status, Field(discriminator="type")]

agent_message_adapter: TypeAdapter[AgentMessage] = TypeAdapter(AgentMessage)
engine_message_adapter: TypeAdapter[EngineMessage] = TypeAdapter(EngineMessage)