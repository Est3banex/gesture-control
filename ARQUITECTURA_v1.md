# Control por gestos para Windows · Diseño de Arquitectura v1

> Fecha: 2026-11-29 · Estado: primera versión, sujeta a ajustes tras medir en los hitos 1 y 3.

La v1 reconoce gestos de una mano con la webcam del portátil y los convierte en acciones de ventanas de Windows, con menos de 150 ms de latencia y menos de 1 falso positivo por hora. Se ejecuta en local para un único usuario: la inferencia va en un contenedor Docker y un agente ligero en Windows captura la cámara y ejecuta las acciones.

---

## 1. Contexto, restricciones y atributos de calidad

### Flujos núcleo

| ID | Flujo núcleo | Actor o disparador | Tipo | Frecuencia |
|---|---|---|---|---|
| F1 | Reconocer un gesto y ejecutar su acción | Webcam (stream continuo) | Lectura → escritura en el SO, síncrono, tiempo real | 30 frames/s mientras está activo |
| F2 | Grabar muestras etiquetadas para el dataset | Usuario (modo grabación) | Escritura, síncrono | Sesiones de 10–20 min, unas pocas por semana |
| F3 | Entrenar, evaluar y exportar el modelo | Usuario (comando CLI) | Escritura, asíncrono (batch) | Tras cada cambio de dataset |
| F4 | Recargar el mapeo gesto → acción | Usuario edita YAML | Lectura, síncrono | Ocasional |
| F5 | Activar o pausar el reconocimiento | Gesto de activación (clutch), hotkey o ícono de bandeja | Escritura de estado, síncrono | Decenas de veces al día |

### Atributos de calidad

| Atributo | Objetivo | Origen |
|---|---|---|
| Latencia F1 (frame capturado → acción), p95 | ≤ 150 ms, sin contar el tiempo de sostener el gesto a propósito | Supuesto. Presupuesto: captura 33 ms + JPEG 5 ms + detección de mano 15–30 ms + clasificador < 2 ms + suavizado 1 frame (33 ms) + SendInput < 5 ms ≈ 125 ms |
| Volumen F1 | 30 mensajes/s de ida y 30 de vuelta por localhost | 1 usuario × 30 FPS. JPEG 640×480 ≈ 30–50 KB → ≈ 1,5 MB/s; trivial en localhost |
| Exactitud del clasificador | Macro-F1 ≥ 0,95 en test, con la clase «ninguno» incluida | Supuesto, ajustable tras el hito 2 |
| Falsos positivos | ≤ 1 acción no deseada por hora de uso normal | Supuesto; se mide en el hito 3 |
| Consumo | ≤ 25 % de un núcleo de CPU en reposo con la cámara activa | Supuesto |
| Datos | Dataset de landmarks ≈ 15 MB | 10 gestos × 500 muestras × 252 B ≈ 1,3 MB estáticos + 5 gestos × 300 secuencias × 30 frames × 252 B ≈ 11 MB dinámicos |
| Disponibilidad | Si falla, el PC sigue funcionando sin gestos; reinicio ≤ 5 s | Decisión de diseño |
| Privacidad | Ningún frame de video se guarda ni sale del equipo por defecto | Requisito: la cámara apunta a la cara del usuario |

- **Restricciones:** 1 desarrollador; Windows 11 con Docker Desktop sobre WSL2; solo la webcam integrada; sin GPU obligatoria; sin plazo fijo.
- **Supuestos:** Windows 11 (los atajos de snap son iguales en Windows 10); CPU x86-64 de 4 núcleos o más; una sola mano en v1; Python 3.11 o 3.12.
- **Preguntas abiertas:** ¿Windows 10 u 11? ¿GPU NVIDIA disponible? ¿Experiencia actual con Python y ML?

---

## 2. Referentes técnicos y frontera del MVP

Los referentes coinciden en el mismo patrón: un modelo preentrenado localiza la mano y sus 21 puntos, y un clasificador pequeño, entrenado con datos propios, decide el gesto. La v1 adopta ese patrón.

| Referente | Problema equivalente | Qué se adopta | Qué se descarta y por qué |
|---|---|---|---|
| [MediaPipe Gesture Recognizer](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer) | Gestos en tiempo real desde una cámara RGB | Dos etapas: landmarks + clasificador; clase obligatoria `none`; umbral de confianza | Soporte multiplataforma y Model Maker como camino principal: aquí el clasificador lo entrenas tú |
| [Kazuhito00/hand-gesture-recognition-using-mediapipe](https://github.com/Kazuhito00/hand-gesture-recognition-using-mediapipe) | Señas estáticas y gestos de dedo con webcam | MLP sobre keypoints normalizados; historial de puntos; grabación con tecla de etiqueta | API antigua de MediaPipe y TensorFlow; aquí se usa la API Tasks y PyTorch |
| [HaGRID](https://github.com/hukenovs/hagrid) | Gestos para controlar dispositivos, 18 clases + `no_gesture` | Vocabulario pensado para control; clase de «no gesto» grande; división de datos por persona | Entrenar un detector sobre 723 GB de imágenes |
| [On-device Real-time Hand Gesture Recognition](https://arxiv.org/abs/2111.00038) (Google, 2021) | Reconocimiento en el dispositivo y en tiempo real | Ejecutar el clasificador solo cuando hay mano rastreada | Optimizaciones móviles específicas |

| Dentro de la v1 | Fuera de la v1 | Condición para incorporarlo |
|---|---|---|
| Webcam integrada, una mano | Cámara externa (ESP32, Pi) | Cuando la webcam limite: ángulo incómodo o FPS < 20 sostenidos |
| 6–8 gestos estáticos + 3–4 dinámicos | Gestos de dos manos | Cuando haya > 10 acciones y falten gestos de una mano distinguibles |
| Snap, mover ventana entre monitores, maximizar, minimizar, zoom, escritorio virtual | Mover una pestaña entre monitores | Con extensión de navegador, cuando lo demás cumpla los objetivos |
| Zoom continuo por distancia pulgar–índice | Cursor del mouse con la mano | Si se pide y el jitter medido es < 1 % del ancho de pantalla |
| Inferencia en CPU dentro de Docker | GPU en el contenedor | Si la detección de mano supera 40 ms p95 en CPU |
| Configuración YAML gesto → acción | Interfaz gráfica de configuración | Cuando el YAML tenga > 20 entradas o lo use otra persona |
| Overlay mínimo e ícono de bandeja | Instalador, autoarranque | Tras 2 semanas de uso diario sin tocar el código |
| Un solo usuario, modelo propio | Calibración y modelos por persona | Cuando otra persona lo use y su macro-F1 baje > 5 puntos |

---

## 3. Topología del sistema

Tres piezas: un agente nativo en Windows, un contenedor de inferencia siempre activo y un contenedor de entrenamiento bajo demanda. Se comunican por WebSocket en localhost y por archivos en volúmenes montados. Los frames bajan del agente al motor y solo suben eventos ya decididos: el agente no sabe nada de modelos y el motor no puede tocar ventanas.

```mermaid
flowchart TB
  subgraph Host["Windows · agente en Python nativo"]
    CAP["Captura (OpenCV)<br/>webcam 30 FPS, JPEG + frame_id"]
    CLI["Cliente WebSocket<br/>timeout 200 ms, reconexión"]
    ACT["Acciones Win32<br/>catálogo cerrado, SendInput"]
    WIN["Ventanas y monitores"]
  end
  subgraph Engine["VM de WSL2 · contenedor engine"]
    SRV["Servidor FastAPI<br/>/ws y /health, token"]
    MP["MediaPipe HandLandmarker<br/>21 puntos x, y, z"]
    NORM["Normalización (core)<br/>vector de 63"]
    CLF["Clasificadores ONNX<br/>MLP estáticos · GRU dinámicos"]
    SM["Máquina de estados<br/>clutch, voto, umbral, cooldown"]
  end
  subgraph Vol["Volúmenes montados"]
    CFG[("config/<br/>actions.yaml, gestures.yaml")]
    MOD[("models/<br/>ONNX activo + metrics.json")]
    DAT[("data/<br/>Parquet versionado con DVC")]
  end
  TRAIN["Contenedor train (PyTorch)<br/>bajo demanda, perfil de Compose"]

  CAP --> CLI
  CLI -->|"WebSocket 127.0.0.1 · frames JPEG"| SRV
  SRV -->|"eventos JSON"| CLI
  CLI --> ACT --> WIN
  SRV --> MP --> NORM --> CLF --> SM -->|evento| SRV
  CFG -->|lee| SM
  MOD -->|carga modelo activo| CLF
  NORM -->|escribe en F2| DAT
  DAT -->|lee| TRAIN
  TRAIN -->|exporta ONNX| MOD
```

| Componente | Responsabilidad | Requisito que lo justifica |
|---|---|---|
| Agente (Windows) | Capturar la webcam, enviar frames, ejecutar acciones de un catálogo cerrado, bandeja y overlay | Solo un proceso nativo puede usar la webcam y `SendInput` (ADR-1) |
| Motor `engine` (Docker) | Landmarks, normalización, clasificadores ONNX, máquina de estados, grabación del dataset | Modelo en contenedor; misma versión de MediaPipe al grabar y al inferir |
| Contenedor `train` (Docker, bajo demanda) | Entrenar, evaluar, exportar ONNX, escribir métricas | F3 es batch; PyTorch fuera de la imagen de inferencia (ADR-3) |
| `config/` | Mapeo gesto → acción y lista de gestos; dueño: el motor | F4 |
| `models/` | Modelos versionados y el activo; lo escribe `train`, el motor solo lo lee | F1, F3 |
| `data/` | Dataset de landmarks; lo escribe el motor en modo grabación, `train` solo lo lee | F2, F3 |

### F1 · Reconocer un gesto y ejecutar su acción

1. El agente lee un frame, le asigna `frame_id` y `ts_ms`, y lo codifica en JPEG (calidad 80).
2. Lo envía por WebSocket. Si el motor no ha respondido al anterior, descarta el frame en vez de encolarlo.
3. El motor decodifica el JPEG y llama a `detect_for_video(ts_ms)` de MediaPipe. Sin mano detectada, vacía la ventana de secuencia y responde un estado.
4. La normalización produce el vector de 63 valores y lo añade a la ventana de 30 frames.
5. El MLP clasifica cada frame. La GRU clasifica la ventana cada 3 frames, cuando está llena.
6. La máquina de estados aplica voto, umbral, clutch y cooldown, y busca la acción en `actions.yaml`.
7. El motor envía el evento. El agente comprueba que la acción está en su catálogo y que hay una ventana activa, y ejecuta `SendInput`.
8. El agente registra la latencia de `frame_id` a acción.

### F2 a F5

- **F2 · Grabar muestras.** El agente entra en modo grabación y envía la etiqueta activa (se cambia con una tecla). El motor hace los pasos 3 y 4, guarda cada vector y, al cerrar la sesión, renombra el Parquet en `data/`. En este modo no se ejecutan acciones.
- **F3 · Entrenar.** `docker compose --profile train run train` lee `data/`, divide por sesión y persona, entrena baseline, MLP y GRU, evalúa, exporta ONNX, verifica paridad con PyTorch y escribe `models/<model_id>/`. Activar un modelo es cambiar `models/active.json`; el motor lo recarga.
- **F4 · Recargar configuración.** El motor vigila `actions.yaml`, lo valida y lo aplica sin reiniciar.
- **F5 · Activar o pausar.** Palma sostenida 0,4 s → ARMADO durante 3 s; puño o fin del tiempo → DESARMADO. La hotkey y la bandeja del agente envían `pause` o `resume`.

### Contrato de mensajes (v1)

```json
// agente → motor: cabecera JSON seguida del JPEG en el mismo mensaje binario
{"type": "frame", "v": 1, "frame_id": 12345, "ts_ms": 1764460800123, "w": 640, "h": 480, "mode": "run", "label": null}

// agente → motor: control
{"type": "control", "v": 1, "cmd": "start_recording", "label": "palm"}

// motor → agente: evento de acción
{"type": "event", "v": 1, "event_id": "12345:swipe_right", "frame_id": 12345, "gesture": "swipe_right", "confidence": 0.93, "action": "snap_right", "params": {}, "engine_ms": 21}

// motor → agente: estado, 1 vez por frame procesado
{"type": "status", "v": 1, "frame_id": 12346, "hand": true, "armed": true, "top": "palm", "confidence": 0.97}
```

El campo `v` permite cambiar el contrato sin romper el agente; ambos lados lo definen con los mismos modelos Pydantic del paquete `core`.

---

## 4. Qué modelo se entrena

Deep learning ligero: dos redes neuronales pequeñas entrenadas en PyTorch sobre landmarks de la mano, no sobre píxeles. La detección de la mano la hace MediaPipe Hand Landmarker preentrenado, que no se reentrena.

| Etapa | Qué hace | Técnica | ¿Se entrena? |
|---|---|---|---|
| 1. Detección y landmarks | Encuentra la mano y devuelve 21 puntos (x, y, z) y lateralidad | MediaPipe Hand Landmarker, API Tasks, modo VIDEO | No, preentrenado |
| 2. Normalización | Puntos relativos a la muñeca, escalados por tamaño de mano, mano izquierda espejada → vector de 63 | Código determinista (NumPy) | No |
| 3a. Gestos estáticos | Clasifica la pose de un frame | MLP 63 → 128 → 64 → N, ReLU, dropout 0,2, softmax (≈ 17 000 parámetros) | Sí |
| 3b. Gestos dinámicos | Clasifica una ventana de 30 frames (≈ 1 s) | GRU de 1 capa, 64 unidades, sobre posición + velocidad (126 valores); alternativa: TCN 1D | Sí |
| 4. Decisión | Convierte probabilidades en una acción segura: voto en 5 frames, umbral 0,85, clutch, cooldown | Máquina de estados | No, se configura |

**Por qué esta elección:**

- **Landmarks y no píxeles:** ignoran fondo, luz y color de piel; bastan cientos de muestras por gesto y se entrena en minutos en CPU.
- **MLP para lo estático:** una pose es un vector fijo. En el hito 2 se compara con un baseline de scikit-learn (SVM o Random Forest).
- **GRU para lo dinámico:** un swipe es una trayectoria; primero se prueba una regla sobre la velocidad de la muñeca como baseline.
- **Exportar a ONNX:** el contenedor sirve con ONNX Runtime en CPU, sin PyTorch en la imagen.
- **CNN sobre píxeles:** queda para una v2 de aprendizaje (p. ej. afinar MobileNetV3 con un subconjunto de HaGRID).

### Vocabulario de gestos (v1)

| Gesto | Tipo | Acción en Windows |
|---|---|---|
| Palma abierta sostenida 0,4 s | Estático | Armar el modo comando (clutch) durante 3 s |
| Swipe izquierda / derecha | Dinámico | Snap a la mitad izquierda / derecha (Win + ← / →) |
| Swipe arriba / abajo | Dinámico | Maximizar / restaurar o minimizar (Win + ↑ / ↓) |
| Pulgar señalando izquierda / derecha | Estático | Mover la ventana al otro monitor (Win + Shift + ← / →) |
| Pinza (pulgar + índice) | Continuo | Zoom por pasos: abrir = Ctrl + «+», cerrar = Ctrl + «−» |
| Puño sostenido 0,4 s | Estático | Desarmar y pausar |
| Ninguno | Clase de rechazo | Nada. Se entrena con movimiento cotidiano: escribir, hablar, tomar café |

Las acciones solo se ejecutan con el modo comando armado.

---

## 5. Modelo de datos y persistencia

No hay base de datos: todo son archivos versionados (≈ 15 MB de dataset, < 1 MB por modelo, un solo usuario).

- **Formatos:** Parquet (pandas/pyarrow) para muestras, JSON para manifiestos, ONNX para modelos, YAML para configuración. Versionado con DVC o Git LFS, para que cada modelo apunte a la versión exacta del dataset.
- **Consistencia:** cada sesión de grabación escribe a un archivo temporal y lo renombra al terminar. Un modelo solo se activa si su `metrics.json` supera los umbrales de la sección 1.

| Entidad | Campos (tipo) | Clave y relaciones | Restricciones |
|---|---|---|---|
| `Session` | `session_id` (uuid), `started_at` (timestamp), `camera` (str), `resolution` (str), `lighting` (enum: día, noche, artificial), `subject_id` (str), `notes` (str) | PK `session_id`; 1 → N `Sample` y `Sequence` | `subject_id` obligatorio (división train/test por persona) |
| `Sample` (estático) | `sample_id` (uuid), `session_id` (uuid), `label` (str), `handedness` (enum), `landmarks` (float32[63] normalizados), `raw_landmarks` (float32[63]), `score` (float32), `ts_ms` (int64) | PK `sample_id`; FK `session_id` | `label` ∈ `gestures.yaml`; `score` ≥ 0,5 |
| `Sequence` (dinámico) | `seq_id` (uuid), `session_id` (uuid), `label` (str), `frames` (float32[30][63]), `ts_ms` (int64[30]), `fps_measured` (float32) | PK `seq_id`; FK `session_id` | Exactamente 30 frames; `ts_ms` estrictamente creciente |
| `ModelArtifact` | `model_id` (semver + hash), `kind` (enum: static, dynamic), `onnx_path` (str), `labels` (str[]), `dataset_rev` (str), `metrics` (JSON), `created_at` (timestamp) | PK `model_id`; referencia una revisión del dataset | Solo uno activo por `kind` |
| `ActionMapping` (YAML) | `gesture` (str), `action` (str), `params` (dict), `hold_ms` (int), `cooldown_ms` (int), `requires_armed` (bool) | Clave `gesture` | `gesture` existe en el modelo activo; `action` existe en el catálogo del agente |

| Flujo | Acceso principal | Cómo se sirve |
|---|---|---|
| F1 | Cargar modelo activo y mapeo al arrancar | `models/active.json` y `config/actions.yaml`, todo en memoria |
| F2 | Añadir muestras de una sesión | Un Parquet por sesión: `data/static/<session_id>.parquet` |
| F3 | Leer todo el dataset, dividido por `subject_id` y `session_id` | Lectura completa en memoria; sin índices |
| F4 | Recargar el mapeo | `watchdog` + validación Pydantic antes de aplicar |

- **Crecimiento:** ≈ 1 MB por sesión, 3 sesiones/semana → ≈ 150 MB a 1 año, ≈ 450 MB a 3 años. Se conservan los 5 últimos modelos.
- **Video:** desactivado por defecto; un modo de depuración opcional guarda clips de 2 s alrededor de un falso positivo.
- **Respaldo:** el remoto de DVC o Git LFS.

---

## 6. Resiliencia, seguridad y observabilidad

Ante cualquier fallo, el sistema se desarma y el PC sigue funcionando sin gestos. Las acciones nunca se reintentan: no son idempotentes.

| Dependencia | Fallo | Detección | Reacción | Lo que ve el usuario |
|---|---|---|---|---|
| Webcam | Ocupada, desconectada o bloqueada por privacidad | `VideoCapture.read()` falla 10 frames seguidos | Desarma; reintenta cada 2 s con backoff hasta 30 s | Ícono gris, «cámara no disponible» |
| Contenedor | Caído o reiniciándose | WebSocket cerrado o sin respuesta en 200 ms | Desarma; reconecta con backoff 0,5 → 8 s con jitter; descarta frames | Ícono rojo, «motor desconectado» |
| Contenedor | Lento | Respuesta de un frame de hace > 200 ms | Descarta la respuesta vieja; buffer de 1 frame | Menos FPS en el overlay |
| Modelo ONNX | Ausente, corrupto o etiquetas incoherentes | Checksum y forma de entrada/salida al arrancar | Mantiene el modelo anterior; sin modelo, no arranca | Mensaje claro en el arranque |
| `actions.yaml` | Inválido o gesto inexistente | Validación Pydantic | Conserva la configuración anterior | «Configuración rechazada: <motivo>» |
| `SendInput` | Ventana de administrador (UIPI) o pantalla completa exclusiva | Retorno 0 o la ventana no cambió | Registra; no reintenta | «Esa ventana no acepta acciones» |
| Ventana activa | No hay ventana o es el escritorio | `GetForegroundWindow` antes de actuar | No actúa | Nada |
| El modelo | Falso positivo | Hotkey «fue un error» | Clutch, umbral 0,85, voto en 5 frames, cooldown 600 ms, desarme a los 3 s | Deshace con la acción inversa |

- **Idempotencia:** cada evento lleva `event_id` = `frame_id` + gesto; el agente ignora repetidos y aplica cooldown por gesto.
- **Picos:** sin colas persistentes; cola de tamaño 1 en cada extremo (sin DLQ, riesgo aceptado: un frame perdido no tiene valor).

| Componente | Redundancia o riesgo aceptado |
|---|---|
| Agente | Instancia única; si cae, no hay gestos y nada más se rompe |
| Contenedor | Instancia única con `restart: unless-stopped` |
| Webcam | Única en v1 |

- **Seguridad:** WebSocket publicado solo en `127.0.0.1`; token compartido generado en la primera ejecución; contenedor no root con sistema de archivos de solo lectura salvo `/models`; agente sin privilegios de administrador y con catálogo cerrado de acciones (el YAML no puede lanzar comandos).
- **Privacidad:** frames solo por localhost, descartados tras la inferencia; interruptor global e indicador visible de cámara activa.
- **Observabilidad:** logs JSON con `structlog` y `frame_id` como correlación; métricas por etapa (captura, red, landmarks, clasificador, acción): latencia p50/p95, FPS, distribución de confianza, acciones por hora y falsos positivos marcados por hora, en archivo rotativo y overlay de depuración.

---

## 7. Decisiones arquitectónicas (ADR)

### ADR-1 · Agente en Windows + motor en Docker, unidos por WebSocket local

- **Contexto:** el modelo debe correr en contenedor. Docker Desktop ejecuta los contenedores en una VM de WSL2, que no puede usar `SendInput` sobre el escritorio ni ve la webcam sin pasos extra (WSL no incluye drivers UVC por defecto).
- **Decisión:** el agente nativo captura frames, los envía en JPEG por WebSocket a `127.0.0.1` y ejecuta acciones. El contenedor corre MediaPipe, normalización, modelos ONNX y máquina de estados.
- **Alternativa descartada:** pasar la webcam al contenedor con `usbipd-win`: exige recompilar el kernel de WSL, se rompe con actualizaciones y las acciones seguirían necesitando un proceso en el host.
- **Trade-off:** JPEG añade ≈ 10 ms y hay dos procesos. Si la latencia p95 supera 150 ms, MediaPipe pasa al host y solo viajan landmarks (252 B por frame).

### ADR-2 · Landmarks + MLP/GRU en vez de CNN sobre píxeles

- **Contexto:** dataset propio de ≈ 5 000 muestras; CPU sin GPU garantizada; 150 ms de latencia.
- **Decisión:** MediaPipe Hand Landmarker preentrenado + MLP (estáticos) + GRU (dinámicos), entrenados por el usuario.
- **Alternativa descartada:** afinar una CNN (MobileNetV3) sobre recortes de la mano: necesita decenas de miles de imágenes, GPU y más latencia en CPU.
- **Trade-off:** se depende de MediaPipe; si no detecta la mano, no hay gesto. Se revisa si los frames sin mano detectada con la mano visible superan el 10 %.

### ADR-3 · PyTorch para entrenar y ONNX Runtime para servir

- **Contexto:** el usuario quiere entrenar su propio modelo; la imagen de inferencia debe ser pequeña.
- **Decisión:** entrenar en PyTorch, exportar con `torch.onnx.export`, servir con `onnxruntime` en CPU.
- **Alternativa descartada:** MediaPipe Model Maker: oculta el entrenamiento y no cubre gestos dinámicos. Se usa en el hito 2 solo como referencia de exactitud.
- **Trade-off:** hay que escribir el entrenamiento y verificar paridad PyTorch–ONNX. Si la GRU no exporta bien, se cambia a TCN 1D.

---

## 8. Stack tecnológico y repositorio

Un monorepo con cuatro paquetes Python y dos imágenes Docker.

| Capa | Tecnología | Para qué |
|---|---|---|
| Lenguaje y entorno | Python 3.11 o 3.12 (confirmar la versión soportada por `mediapipe`), `uv` con workspaces | Un solo lenguaje; dependencias por paquete |
| Captura (agente) | `opencv-python` (MSMF o DirectShow) | Leer la webcam en Windows |
| Acciones (agente) | `pywin32` y `ctypes` (`SendInput`, `SetWindowPos`, `GetForegroundWindow`, `EnumDisplayMonitors`) | Atajos, ventanas y monitores |
| UI del agente | `pystray`, ventana OpenCV como overlay | Estado visible sin GUI completa |
| Comunicación | `websockets` (agente), FastAPI + Uvicorn (motor) | Bidireccional, baja latencia; `/health` |
| Mensajes y configuración | Pydantic v2, PyYAML, `watchdog` | Contrato tipado y recarga en caliente |
| Visión (motor) | `mediapipe` (Tasks), `opencv-python-headless`, NumPy | Landmarks |
| Inferencia (motor) | `onnxruntime` (CPU) | MLP y GRU exportados |
| Entrenamiento | PyTorch (CPU), scikit-learn, pandas + pyarrow, matplotlib, Jupyter | Entrenar, comparar y evaluar |
| Datos y modelos | DVC o Git LFS | Versionado fuera de git |
| Logs | `structlog` | Logs JSON con `frame_id` |
| Calidad | `ruff`, `pytest`, `mypy`, `pre-commit` | Lint, pruebas y tipos |
| Contenedores | Docker Desktop (WSL2), Compose con perfiles `engine` y `train` | Motor siempre arriba; entrenamiento bajo demanda |
| CI | GitHub Actions: lint + tests + build | Cada push verificado |

```text
gesture-control/
├── pyproject.toml            # workspace de uv
├── docker-compose.yml        # perfiles: engine, train
├── config/
│   ├── gestures.yaml         # etiquetas y tipo (estático, dinámico, continuo)
│   └── actions.yaml          # gesto → acción, hold_ms, cooldown_ms
├── packages/
│   ├── core/                 # compartido: mensajes Pydantic + normalización de landmarks
│   ├── agent/                # solo Windows: captura, cliente WS, acciones, bandeja, overlay
│   │   └── src/gesture_agent/actions/{catalog.py, win32.py}
│   ├── engine/               # imagen Docker de inferencia
│   │   ├── Dockerfile
│   │   └── src/gesture_engine/{server.py, landmarks.py, classifiers.py, state_machine.py, recorder.py}
│   └── training/             # imagen Docker de entrenamiento
│       ├── Dockerfile
│       ├── src/gesture_training/{dataset.py, models.py, train.py, evaluate.py, export.py}
│       └── notebooks/
├── data/                     # versionado con DVC: static/, dynamic/
├── models/                   # active.json + <model_id>/{model.onnx, labels.json, metrics.json}
├── tests/
│   ├── fixtures/             # landmarks y clips grabados para pruebas reproducibles
│   └── e2e/
└── .github/workflows/ci.yml
```

- **`core` es la pieza más importante:** la normalización debe ser idéntica al entrenar y al inferir; si se duplica, el modelo se degrada sin error (*training-serving skew*). Lleva pruebas con vectores fijos.
- **La grabación (F2) pasa por el motor,** para usar la misma versión de MediaPipe que en producción. El motor escribe en el volumen `./data`.
- **El agente se prueba sin cámara:** `FileSource` reproduce clips grabados y `DryRunActions` registra acciones en vez de ejecutarlas.

---

## 9. Ruta de construcción y verificación

El hito 1 valida el supuesto de mayor riesgo, la latencia a través de Docker, antes de grabar datos. Cada hito deja algo que funciona de punta a punta.

| Hito | Alcance | Entregable verificable | Prueba de validación |
|---|---|---|---|
| 1. Esqueleto F1 | Agente: captura + cliente WS + una acción (Win + →). Motor en Docker: MediaPipe + regla sin ML (contar dedos). `core` con el contrato | Mostrar 2 dedos hace snap a la derecha pasando por el contenedor | e2e con clip grabado (`FileSource` + `DryRunActions`) produce el evento; latencia p95 ≤ 150 ms durante 5 min en vivo |
| 2. Dataset y modelo estático (F2, F3) | Modo grabación; 6 gestos + «ninguno», ≥ 400 muestras por clase en ≥ 3 sesiones con luz distinta; baseline scikit-learn, MLP, Model Maker de referencia; export ONNX; carga de `active.json` | Modelo estático activo con `metrics.json` y matriz de confusión | Macro-F1 ≥ 0,95 en sesión no vista; diferencia PyTorch vs ONNX < 1e-4; tests de normalización |
| 3. Uso seguro (F4, F5) | Máquina de estados; catálogo completo de acciones; YAML con recarga; bandeja; cada fila de modos de fallo | Usable a diario con gestos estáticos | 1 h de uso normal con ≤ 1 falso positivo; detener el contenedor desarma y reconecta en ≤ 10 s; YAML inválido rechazado; webcam ocupada detectada |
| 4. Gestos dinámicos y continuos | Secuencias; baseline de velocidad; GRU (o TCN); swipes en 4 direcciones; zoom por pinza | Swipes y pinza activos junto a los estáticos | Macro-F1 ≥ 0,90 en dinámicos con sesión no vista; ≤ 1 falso positivo por hora con todo activo |
| 5. Observabilidad y pulido | Métricas por etapa, overlay, hotkey «falso positivo», CI, README | Métricas y overlay con p95 por etapa | CPU ≤ 25 % de un núcleo en reposo; CI verde; un clon limpio arranca siguiendo solo el README |

### Checklist de verificación

| # | Verificación | Resultado | Por qué |
|---|---|---|---|
| 1 | Complejidad proporcional al equipo y la carga | Sí | 2 procesos justificados por runtime distinto inevitable (ADR-1); sin BD, colas ni GPU |
| 2 | Cada decisión clave tiene ADR | Sí | ADR-1, 2 y 3 con los cuatro campos |
| 3 | Diagrama con protocolos, límites y almacenes | Sí | Sección 3 |
| 4 | Puntos únicos de fallo, timeouts e idempotencia | Sí | Tabla de modos de fallo; timeout 200 ms; `event_id` + cooldown; acciones sin reintento |
| 5 | Modelo de datos sin cuellos de botella | Sí | Todo cabe en memoria (≈ 450 MB a 3 años) |
| 6 | Frontera fuera de alcance | Sí | Tabla In/Out de la sección 2 |

- **No verificable hasta medir:** latencia p95 (hito 1), falsos positivos por hora (hito 3) y consumo de CPU (hito 5).
- **Preguntas abiertas:** versión de Windows; GPU; experiencia actual con Python y ML; repositorio en GitHub (público o privado).
