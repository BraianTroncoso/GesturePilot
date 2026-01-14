# GesturePilot - Contexto del Proyecto

> Última actualización: 2026-01-14 17:40
> Estado: FUNCIONANDO - MCP Server + Voice Mode probados

---

## Resumen del Proyecto

**GesturePilot** es un MCP server que permite controlar Claude Code mediante gestos de mano detectados por cámara. El objetivo es programar de pie, sin tocar el teclado.

### Stack Tecnológico
- **Python 3.10+**
- **OpenCV**: Captura de cámara
- **MediaPipe**: Detección de manos (21 landmarks)
- **MCP SDK**: Servidor para Claude Code
- **Pydantic**: Configuración y validación
- **Faster-Whisper**: Transcripción de voz local (sin API key)
- **SoundDevice**: Captura de audio del micrófono

---

## Estructura del Proyecto

```
GesturePilot/
├── pyproject.toml              # Configuración del proyecto
├── README.md                   # Documentación básica
├── .env.example                # Variables de entorno ejemplo
├── .gitignore                  # Archivos ignorados
│
├── src/gesture_pilot/          # Código fuente principal
│   ├── __init__.py             # Versión del paquete + exports Controller
│   ├── __main__.py             # Entry point: python -m gesture_pilot
│   ├── config.py               # Configuración con Pydantic
│   ├── server.py               # MCP Server con tools reales
│   ├── controller.py           # GesturePilotController (orquestador)
│   │
│   ├── gesture/                # Módulo de detección de gestos
│   │   ├── __init__.py         # Exports del módulo
│   │   ├── camera.py           # Captura de video con OpenCV
│   │   ├── gestures.py         # Definición de gestos (Enum + Registry)
│   │   ├── detector.py         # Detección de manos con MediaPipe
│   │   ├── classifier.py       # Clasificación de gestos
│   │   └── models/             # Modelos descargados de MediaPipe
│   │       └── hand_landmarker.task
│   │
│   ├── state/                  # Módulo de máquina de estados
│   │   ├── __init__.py         # Exports del módulo
│   │   ├── states.py           # Definición de estados (Enum)
│   │   ├── transitions.py      # Reglas de transición
│   │   └── machine.py          # StateMachine principal
│   │
│   ├── integration/            # Integraciones externas
│   │   ├── __init__.py         # Exports del módulo
│   │   └── voicemode.py        # Grabación + transcripción con Whisper
│   │
│   └── tools/                  # (Pendiente) MCP tools adicionales
│
├── scripts/                    # Scripts de utilidad
│   ├── run_with_preview.py     # Preview con ventana (espejo siempre activo)
│   ├── test_gestures.py        # Prueba de detección de gestos
│   ├── test_state_machine.py   # Prueba de máquina de estados
│   └── test_controller.py      # Prueba del Controller (headless)
│
├── tests/                      # Tests (pendiente implementar)
├── agent/                      # Documentación para el agente
│   └── CONTEXT.md              # Este archivo
│
└── ~/.claude/commands/         # Comandos slash de Claude Code
    ├── gesture-pilot.md        # Comando completo
    └── gp.md                   # Atajo rápido (SIN emoji en nombre)
```

---

## Fases Completadas

### Fase 1: Foundation ✅
- Estructura de carpetas creada
- `pyproject.toml` con dependencias
- `config.py` con Pydantic para configuración
- `server.py` con MCP server básico
- Health check tool funcionando

### Fase 2: Camera & Detection ✅
- `camera.py`: Captura de video con OpenCV
  - Patrón Context Manager (`with Camera() as cam:`)
  - Generator para stream de frames
- `gestures.py`: Definición de gestos
  - Enum `GestureType`: OPEN_PALM, CLOSED_FIST, THUMBS_UP, THUMBS_DOWN, PEACE
  - Registry con info de cada gesto
- `detector.py`: Detección de manos con MediaPipe
  - Soporta API legacy (mp.solutions) y nueva (mp.tasks)
  - Descarga automática del modelo
  - 21 landmarks por mano
- `classifier.py`: Clasificación de gestos
  - Pattern matching por dedos extendidos
  - GestureTracker con hold time (500ms)

### Fase 3: State Machine ✅
- `states.py`: Estados del sistema
  - IDLE, LISTENING, PAUSED, PROCESSING, PREVIEW, EXECUTING, ERROR
  - Colores y emojis para UI
- `transitions.py`: Reglas de transición
  - Tabla de transiciones válidas
  - Mapeo gesto → evento
- `machine.py`: StateMachine principal
  - Callbacks para cambios de estado
  - Soporte para timeouts
  - Historial de estados

### Fase 4: MCP Integration ✅
- `controller.py`: GesturePilotController
  - Orquesta todos los componentes (Camera, Detector, Classifier, StateMachine)
  - Corre en thread separado (no bloquea)
  - API simple: `start()`, `stop()`, `reset()`
  - Callbacks para state changes, gestures, status, transcriptions
  - Patrón Facade + Observer
  - **Espejo siempre activo** en el procesamiento de frames
  - Soporte opcional para `show_preview` (deshabilitado por defecto para MCP)
- `server.py`: Actualizado con MCP tools reales
  - `gesture_health_check`: Health check del sistema
  - `start_gesture_detection`: Inicia detección
  - `stop_gesture_detection`: Detiene detección
  - `reset_gesture_state`: Reset a IDLE
  - `get_gesture_state`: Estado completo del sistema
  - `get_valid_gestures`: Gestos válidos en estado actual
  - `get_available_gestures`: Lista todos los gestos
  - `get_state_flow`: Diagrama de flujo de estados
- Comandos slash `/gp` y `/gesture-pilot` creados

### Fase 5: Voice Mode Integration ✅
- `integration/voicemode.py`: Sistema de voz completo
  - `AudioRecorder`: Captura audio del micrófono con sounddevice
  - `VoiceTranscriber`: Transcripción con faster-whisper (local, sin API)
  - `VoiceMode`: Orquestador que combina grabación + transcripción
- Integración con Controller:
  - IDLE → LISTENING: Inicia grabación automáticamente
  - LISTENING → PROCESSING: Detiene y transcribe
  - Callbacks para notificar transcripciones
- Configuración en `config.py`:
  - `GESTURE_WHISPER_MODEL`: Modelo (tiny, base, small, medium, large)
  - `GESTURE_WHISPER_LANGUAGE`: Idioma (es, en, etc.)
  - `GESTURE_VOICE_ENABLED`: Habilitar/deshabilitar voz

---

## Gestos Soportados (MVP)

| Gesto | Emoji | Acción | Estado Origen → Destino |
|-------|-------|--------|-------------------------|
| Open Palm | ✋ | Activar escucha | IDLE → LISTENING |
| Closed Fist | ✊ | Procesar | LISTENING → PROCESSING |
| Thumbs Up | 👍 | Confirmar | PREVIEW → EXECUTING |
| Thumbs Down | 👎 | Cancelar | PREVIEW → LISTENING |
| Peace | ✌️ | Pausar/Resumir | LISTENING ↔ PAUSED |

---

## Flujo de Estados

```
                              ┌───────────────┐
                              │     IDLE      │◄──────────────────┐
                              │      💤       │                   │
                              └───────┬───────┘                   │
                                      │ ✋                        │
                                      ▼                           │
                              ┌───────────────┐                   │
              ┌───────────────│   LISTENING   │───────────────┐   │
              │ ✌️            │      🎤       │               │   │
              ▼               └───────┬───────┘               │   │
      ┌───────────────┐               │ ✊                    │   │
      │    PAUSED     │               ▼                       │   │
      │      ⏸️       │       ┌───────────────┐              │   │
      └───────────────┘       │  PROCESSING   │              │   │
                              │      ⏳       │              │   │
                              └───────┬───────┘              │   │
                                      │ auto                 │   │
                                      ▼                       │   │
                              ┌───────────────┐              │   │
                              │    PREVIEW    │──────────────┤   │
                              │      📝       │   timeout    │   │
                              └───────┬───────┘              │   │
                                      │ 👍                   │   │
                                      ▼                       │   │
                              ┌───────────────┐              │   │
                              │   EXECUTING   │──────────────┘   │
                              │      🚀       │                   │
                              └───────────────┘                   │
```

---

## Configuración

### Variables de Entorno (.env)
```bash
# Cámara
GESTURE_CAMERA_INDEX=0
GESTURE_CAMERA_WIDTH=640
GESTURE_CAMERA_HEIGHT=480
GESTURE_CAMERA_FPS=30
GESTURE_CAMERA_MIRROR=true          # Espejo horizontal (siempre activo en código)

# Detección de gestos
GESTURE_MIN_DETECTION_CONFIDENCE=0.7
GESTURE_MIN_TRACKING_CONFIDENCE=0.5
GESTURE_GESTURE_HOLD_TIME_MS=500
GESTURE_LISTENING_TIMEOUT_S=30
GESTURE_PREVIEW_TIMEOUT_S=10

# Debug y Preview
GESTURE_DEBUG_WINDOW=false
GESTURE_SHOW_PREVIEW=false          # Solo para scripts, NO para MCP server
GESTURE_LOG_LEVEL=INFO

# Voice Mode
GESTURE_VOICE_ENABLED=true
GESTURE_WHISPER_MODEL=base          # tiny, base, small, medium, large
GESTURE_WHISPER_LANGUAGE=es         # es, en, etc.
GESTURE_AUDIO_SAMPLE_RATE=16000
GESTURE_AUDIO_CHANNELS=1

# Feedback
GESTURE_FEEDBACK_SOUND=true
```

### MediaPipe
- Versión: 0.10.31 (Tasks API) en Windows
- Versión: 0.10.13 (Legacy API) en Linux/WSL
- El código detecta automáticamente qué API usar

### Claude Code MCP Server
Configuración en `~/.claude/settings.json`:
```json
{
  "mcpServers": {
    "gesture-pilot": {
      "command": "cmd.exe",
      "args": [
        "/c",
        "cd /d C:\\Users\\tronc\\OneDrive\\Escritorio\\proyects\\GesturePilot && .venv-win\\Scripts\\python.exe -m gesture_pilot"
      ]
    }
  }
}
```

**Nota**: Usa `cmd.exe` para ejecutar Python de Windows desde WSL, ya que la cámara solo es accesible desde Windows.

### Comandos Slash de Claude Code 🤚

Se crearon comandos personalizados en `~/.claude/commands/` para invocar los MCP tools fácilmente:

| Comando | Descripción |
|---------|-------------|
| `/gesture-pilot` | Comando completo |
| `/gp` | Atajo rápido |

**Uso:**
```
/gp              → Ver estado actual (get_gesture_state)
/gp health       → Health check del sistema (gesture_health_check)
/gp start        → Iniciar detección (start_gesture_detection)
/gp stop         → Detener detección (stop_gesture_detection)
/gp reset        → Reset a IDLE (reset_gesture_state)
/gp gestures     → Lista todos los gestos (get_available_gestures)
/gp valid        → Gestos válidos ahora (get_valid_gestures)
/gp flow         → Diagrama de estados (get_state_flow)
```

**Archivos creados:**
- `~/.claude/commands/gesture-pilot.md`
- `~/.claude/commands/gp.md`

**IMPORTANTE:** Los nombres de archivo NO deben tener emojis - el emoji va solo en la descripción interna si se quiere.

---

## Resultados de Pruebas

### test_gestures.py (Windows)
```
Camera: 640x480 @ 30fps
FPS: 24.3
Gestos detectados: OPEN_PALM, THUMBS_UP, CLOSED_FIST, POINT_UP
Hold time: 500ms funcionando
```

### test_state_machine.py (Windows)
```
Flujo completo probado:
💤 IDLE → 🎤 LISTENING (✋ Open Palm)
🎤 LISTENING → ⏳ PROCESSING (✊ Closed Fist)
⏳ PROCESSING → 📝 PREVIEW (auto)
📝 PREVIEW → 🚀 EXECUTING (👍 Thumbs Up)
🚀 EXECUTING → 💤 IDLE (auto)

Gestos ignorados correctamente cuando no son válidos en el estado actual.
```

### test_controller.py (Windows)
```
Controller status: STOPPED → STARTING → RUNNING
Camera opened: 640x480 @ 30fps
Flujo probado:
💤 IDLE → 🎤 LISTENING (✋ Open Palm, after 500ms hold)
🎤 LISTENING → ⏳ PROCESSING (✊ Closed Fist, after 733ms hold)
⏳ PROCESSING → 📝 PREVIEW (auto after 1s)

Gestos detectados pero ignorados en PREVIEW: ✋, ✊, 👆
(Solo 👍 y 👎 son válidos en PREVIEW)
```

---

## Fases Pendientes

### Fase 6: Polish
- [ ] Tests unitarios
- [ ] Documentación completa
- [ ] Script de calibración
- [ ] CI/CD

### Pendiente: Integración completa
- [x] ~~Probar flujo completo: gesto → voz → transcripción~~ ✅ Funciona
- [x] ~~Instalar dependencias en Windows~~ ✅ sounddevice 0.5.3, faster-whisper 1.2.1
- [ ] Integrar con hooks de Claude Code para enviar transcripción como prompt

---

## Notas Técnicas

### MediaPipe API Differences
- **Legacy (< 0.10.14)**: `mp.solutions.hands.Hands()`
- **Nueva (>= 0.10.14)**: `mp.tasks.vision.HandLandmarker`
- El detector.py soporta ambas automáticamente

### WSL vs Windows
- WSL2 no tiene acceso directo a cámaras USB
- Para desarrollar con cámara, usar Windows nativo
- usbipd-win puede pasar cámaras a WSL pero es complejo

### Hold Time
- Los gestos deben mantenerse 500ms para activarse
- Evita falsos positivos por gestos accidentales
- Configurable via GESTURE_GESTURE_HOLD_TIME_MS

---

## Comandos Útiles

```bash
# Activar entorno (Windows)
.venv-win\Scripts\activate.bat

# Activar entorno (Linux/WSL)
source .venv/bin/activate

# Instalar en modo desarrollo
pip install -e .

# Probar gestos
python scripts/test_gestures.py

# Probar máquina de estados
python scripts/test_state_machine.py

# Probar controller (headless, sin ventana)
python scripts/test_controller.py

# Ejecutar MCP server
python -m gesture_pilot
```

---

## Arquitectura de Clases

```
                    ┌─────────────────────────────────────┐
                    │      GesturePilotController         │
                    │  (Orquesta todos los componentes)   │
                    └─────────────────┬───────────────────┘
                                      │
        ┌─────────────┬───────────────┼───────────────┬─────────────┬─────────────┐
        │             │               │               │             │             │
        ▼             ▼               ▼               ▼             ▼             ▼
    Camera      HandDetector   GestureClassifier  GestureTracker  StateMachine  VoiceMode
        │             │               │               │             │             │
        ▼             ▼               ▼               ▼             ▼             ▼
      Frame     HandDetection  GestureClassification GestureState  StateContext  Transcription


VoiceMode (integration/voicemode.py)
        │
        ├── AudioRecorder ──► sounddevice (captura micrófono)
        │
        └── VoiceTranscriber ──► faster-whisper (STT local)


MCP Server (server.py)
        │
        ▼
GesturePilotController ───► Callbacks ───► Claude Code
        │
        ├── start_gesture_detection()
        ├── stop_gesture_detection()
        ├── get_gesture_state()
        ├── reset_gesture_state()
        │
        └── on_transcription() ───► Transcripción de voz
```

---

## Próximos Pasos Inmediatos

### Completado (2026-01-14 18:15):
- ✅ MCP Server configurado y funcionando
- ✅ Comandos slash `/gp` y `/gesture-pilot` funcionando
- ✅ MediaPipe 0.10.31 + Tasks API funcionando
- ✅ Voice Mode con VAD (Voice Activity Detection)
- ✅ Dependencias: sounddevice, faster-whisper, pyautogui, pyperclip
- ✅ **Flujo 100% automático**: palma → habla → silencio → auto-envía
- ✅ **Auto-envío a Claude Code** usando Windows API
- ✅ **Preview con espejo** activado por defecto
- ✅ **Hold time 3 segundos** para activar gestos
- ✅ **VAD silencio 3 segundos** para auto-procesar
- ✅ **Watchdog**: auto-termina cuando Claude Code cierra
- ✅ **Re-enfoca preview** después de enviar (evita minimización)

### Configuración Actualizada

| Parámetro | Valor | Descripción |
|-----------|-------|-------------|
| `gesture_hold_time_ms` | **3000** | 3 segundos para activar gesto |
| `silence_timeout` | **3.0** | 3 segundos de silencio para auto-enviar |
| `show_preview` | **true** | Ventana visual siempre activa |
| `camera_mirror` | **true** | Espejo horizontal |

### Ventana de Preview

La ventana muestra:
- **Barra superior**: Estado actual (IDLE, LISTENING [REC], etc.)
- **Indicador REC**: Círculo rojo pulsante cuando graba
- **Tiempo de grabación**: Segundos transcurridos
- **Barra de progreso**: Progreso del hold time (3s)
- **Transcripción**: Última transcripción con tiempo
- **Barra inferior**: Gestos válidos y atajos [Q] Salir [R] Reset

### Flujo Simplificado (100% Automático)

```
1. /gp start           → Inicia detección + abre ventana
2. ✋ Open Palm (3s)   → LISTENING + REC (grabando)
3. Hablar comando      → Se graba audio
4. 🔇 Silencio (3s)    → Auto:
                          - Detiene grabación
                          - Transcribe con Whisper
                          - Enfoca terminal de Claude Code
                          - Pega y envía (Ctrl+V + Enter)
                          - Re-enfoca ventana preview
                          - Vuelve a IDLE
```

**No necesitas hacer nada más.** Solo habla y deja de hablar.

### Gestos Opcionales

| Gesto | Acción |
|-------|--------|
| ✋ Palma (3s) | Iniciar grabación |
| ✊ Puño (3s) | Cancelar grabación (opcional) |
| ✌️ Peace (3s) | Pausar/Reanudar |

### Comandos Disponibles

| Comando | Descripción |
|---------|-------------|
| `/gp` | Ver estado actual |
| `/gp start` | Iniciar detección |
| `/gp stop` | Detener detección |
| `/gp reset` | Reset a IDLE |
| `/gp gestures` | Lista de gestos |
| `/gp flow` | Diagrama de estados |

### Watchdog

El sistema se auto-termina cuando cierras Claude Code:
- Monitorea el PID del proceso padre
- Si el padre muere, cierra la cámara y termina el proceso
- No quedan procesos huérfanos

### Verificación de logs:
```bash
# Ver últimas líneas del log
tail -20 gesture_pilot.log
```
