# Control por gestos · Estado del entorno y modo aprendizaje

> Fecha: 2026-12-06 · Complementa `ARQUITECTURA_v1.md`. Este archivo dice qué está listo, qué falta y cómo se debe trabajar con Claude: construir **y** aprender.

---

## 1. Instrucciones para Claude: modo aprendizaje

El objetivo del proyecto no es solo tener el sistema funcionando, sino que el desarrollador entienda lo que se construye. Experiencia declarada: Python y ML intermedios, con ganas de repasar.

**Reglas de trabajo**

1. **Antes de escribir código, explica el porqué.** Cada archivo o módulo nuevo empieza con 2–4 líneas: qué problema resuelve, por qué existe separado y qué pasaría sin él. Ejemplo: por qué `core` es un paquete aparte (evitar *training-serving skew*).
2. **Concepto nuevo, definición breve.** La primera vez que aparece un término (WebSocket, landmark, ONNX, macro-F1, softmax, GRU, UIPI, idempotencia…), una definición de 1–2 líneas con una analogía o ejemplo concreto del proyecto. No repetirla después, salvo que se pida.
3. **Decisiones con alternativas.** Cuando haya más de una forma razonable de hacer algo, nombrar la elegida, la alternativa descartada y el trade-off, en 3 líneas. Si es una decisión grande, proponer un ADR nuevo (mismo formato de la sección 7 de la arquitectura).
4. **Código en pasos pequeños.** Entregar piezas que se puedan ejecutar y probar solas, con un comando de verificación y qué salida esperar. Evitar volcados de cientos de líneas sin probar.
5. **Mostrar el error también.** Si algo falla, explicar la causa raíz y cómo se diagnostica, no solo la corrección. Ejemplo ya vivido: `libxcb.so.1` faltante → por qué las imágenes `slim` no traen librerías gráficas.
6. **Resumen de cierre por hito**: qué se construyó, qué se aprendió, qué decisión quedó abierta y cómo se midió.
7. **Preguntas de repaso opcionales.** Al terminar cada hito, 2–3 preguntas de comprensión. Solo si el desarrollador las quiere.
8. **Honestidad con lo no medido.** Latencia p95, falsos positivos por hora y CPU no se afirman hasta medirlos (hitos 1, 3 y 5).

**Temas donde conviene profundizar más (repaso útil)**

| Hito | Conceptos a explicar con calma |
|---|---|
| 1 | WebSocket vs HTTP, JPEG y latencia, qué es un landmark, presupuesto de latencia, `SendInput` y UIPI |
| 2 | Normalización (por qué relativo a la muñeca y escalado), división train/test sin fuga de datos, macro-F1 vs exactitud, matriz de confusión, MLP, exportar a ONNX y paridad numérica |
| 3 | Máquina de estados, voto y umbral, falsos positivos vs falsos negativos, idempotencia, backoff con jitter |
| 4 | Secuencias, GRU vs TCN, velocidad como característica, baseline simple antes del modelo complejo |
| 5 | Percentiles (p50/p95), observabilidad, CI |

---

## 2. Estado del entorno

### Confirmado

| Elemento | Estado | Notas |
|---|---|---|
| Windows y WSL2 | Listo | Virtualización y plataforma de máquina virtual habilitadas tras el error inicial. WSL 3.0.5.0 supera el mínimo de Docker |
| Docker Desktop | Funciona | Backend WSL2 |
| Puerto en localhost | Verificado | `127.0.0.1:8080` accesible desde Windows con un contenedor nginx |
| Python | Configurado | Entorno virtual con **3.12** (mediapipe no soporta 3.13 ni 3.14). El sistema tiene además 3.14.4 |
| Repositorio Git | Creado | En `C:\Users\HP\Documents\gesture-control`, enlazado a GitHub, con push hecho. No sincronizado con OneDrive |
| DVC | Inicializado (`dvc init`) | Analíticas anónimas activadas por defecto |
| Modelo de MediaPipe | Fijado | Ver sección 3 |
| Webcam | Funciona | OpenCV instalado; la app de cámara y la captura responden |
| Atajos de Windows | Funcionan | Snap y atajos con Win + flechas |
| Segundo monitor | Sí | El gesto de mover ventana entre monitores se queda en la v1 |

### Por confirmar

- **mediapipe dentro de Docker.** La prueba falló con `libxcb.so.1`. Repetir con las librerías añadidas (sección 4).
- **FPS reales de la webcam.** Se probó que funciona, pero no se anotó la cifra. Esperado: ≈ 30 a 640×480 con luz de interior.
- **Remoto de DVC** (`dvc remote list`) y **analíticas** (`dvc config --global core.analytics false`, si se quieren desactivar).
- **uv** (`uv --version`). El stack lo usa para workspaces; no se ha confirmado que esté instalado.
- **Contenedor `test` de nginx** parado (`docker stop test`).

---

## 3. Modelo de MediaPipe

| Dato | Valor |
|---|---|
| Archivo | `hand_landmarker.task` (HandLandmarker full, float16) |
| Origen | Enlace de la documentación oficial de Google AI Edge, alojado en Hugging Face (`litert-community`) |
| URL | `https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/resolve/main/hand_landmarker.task` |
| SHA256 | `FBC2A30080C3C557093B5DDFC334698132EB341044CCEE322CCF8BCF3607CDE1` |
| Guardado en | `models/hand_landmarker.sha256` (commit y push hechos) |

**Por qué un hash y no una versión.** La documentación solo ofrece «Latest». El hash es la huella del contenido: no cambia al mover o renombrar el archivo y sí cambia si alguien publica otro modelo bajo la misma URL. El Dockerfile debe descargar el archivo y verificar el hash; si no coincide, el build falla. Así grabación e inferencia usan siempre el mismo modelo.

**Nota sobre DVC.** El hash es independiente de DVC: sirve para verificar una descarga externa. El archivo no se versiona en DVC, se descarga en el build.

---

## 4. Siguiente paso inmediato: repetir la prueba de mediapipe

```powershell
docker run --rm python:3.12-slim-bookworm bash -c "apt-get update -qq && apt-get install -y -qq libgl1 libglib2.0-0 libxcb1 && pip install -q mediapipe onnxruntime && python -c 'import mediapipe; print(mediapipe.__version__)'"
```

- Si imprime una versión: esas tres librerías van en el Dockerfile del motor.
- Si pide otra librería: añadirla y repetir.
- Esta prueba solo comprueba que el paquete **se importa**. La detección real de manos se valida en el hito 1.

---

## 5. Decisiones tomadas hasta ahora

| Decisión | Motivo |
|---|---|
| No usar una máquina virtual para el desarrollo | El agente necesita la webcam y `SendInput` sobre el escritorio real (ADR-1). Docker ya trae su propia VM de WSL2 |
| Python 3.12, no 3.13 ni 3.14 | mediapipe no publica soporte para las versiones nuevas |
| Entorno virtual por proyecto | Evita depender de la versión de Python del sistema |
| Git + DVC | Git guarda el código y punteros pequeños; DVC guarda los datos y enlaza cada modelo con la versión exacta del dataset |
| Repositorio privado | La cámara apunta a la cara del usuario; evita exponer muestras de depuración |
| Proyecto en el lado de Windows, fuera de OneDrive | El agente corre en Windows; OneDrive interfiere con `.venv` y los montajes de Docker |
| Modelo de MediaPipe verificado por hash | Reproducibilidad entre grabación e inferencia |
| Test grabado por el propio desarrollador | La división será por sesión, no por persona. Grabar el test en luz y día distintos al entrenamiento |

---

## 6. Avisos técnicos para recordar

- **Recarga de configuración (F4).** Los eventos de cambio de archivo no cruzan de Windows a WSL2. Usar `PollingObserver` de `watchdog` (revisa cada 1–2 s).
- **Puertos.** Publicar siempre como `127.0.0.1:PUERTO:PUERTO`, nunca solo `PUERTO:PUERTO`, para cumplir la regla de seguridad de la arquitectura.
- **Sin administrador.** No ejecutar el agente ni las apps de prueba elevadas: UIPI bloquea `SendInput` hacia ventanas con otro nivel de privilegio.
- **`curl` en PowerShell** es un alias de `Invoke-WebRequest`. Usar `curl.exe` o `-UseBasicParsing`.
- **Luz y FPS.** Con poca luz muchas webcams bajan a ≈ 15 FPS, lo que consume el presupuesto de 150 ms.

---

## 7. Comienzo del hito 1

Alcance (de la arquitectura): agente con captura + cliente WebSocket + una acción (Win + →); motor en Docker con MediaPipe + regla sin ML (contar dedos); `core` con el contrato de mensajes.

Primeras piezas, en este orden, cada una probada antes de pasar a la siguiente:

1. Esqueleto del repositorio: workspace de uv, los cuatro paquetes (`core`, `agent`, `engine`, `training`), `docker-compose.yml` con perfiles y `.gitignore`.
2. `core`: mensajes Pydantic (`frame`, `control`, `event`, `status`) con pruebas.
3. `engine`: Dockerfile con las librerías de sistema y verificación del hash; servidor FastAPI con `/health` y `/ws`.
4. `engine`: landmarks de MediaPipe sobre una imagen fija y luego sobre un clip.
5. `agent`: captura, cliente WebSocket y `DryRunActions` (registra, no ejecuta).
6. Regla de contar dedos y la acción real Win + →.
7. Medición de latencia p95 durante 5 minutos.

**Criterio de éxito del hito:** mostrar 2 dedos hace snap a la derecha pasando por el contenedor, y la latencia p95 ≤ 150 ms. Si no se cumple, se aplica el plan del ADR-1: mover MediaPipe al host y enviar solo landmarks.