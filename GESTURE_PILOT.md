# GesturePilot

### Control Claude Code con gestos de mano - Programa de pie, sin tocar el teclado

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![MCP Compatible](https://img.shields.io/badge/MCP-Compatible-green.svg)](https://modelcontextprotocol.io/)

---

## El Problema

Programar sentado 8+ horas al día es dañino. Quieres:
- Trabajar de pie frente a una pantalla grande
- Dictar código mientras caminas por tu oficina
- Activar comandos de voz sin tocar el teclado
- Una experiencia más natural de "conversación" con tu IA

**VoiceMode MCP** ya resuelve la parte de voz, pero necesitas tus manos en el teclado para activarlo.

---

## La Solución: GesturePilot

Un MCP server que detecta gestos de mano via cámara para controlar Claude Code y otros MCPs de voz.

```
     Tu Mano                    GesturePilot                  Claude Code
    ┌───────┐                   ┌──────────┐                  ┌──────────┐
    │  ✋   │ ──detecta gesto─→ │  trigger │ ──activa voz──→ │  input   │
    │  ✊   │                   │  MCP     │                  │  prompt  │
    │  👍   │                   │  server  │                  │          │
    └───────┘                   └──────────┘                  └──────────┘
```

**No reinventamos la rueda**: GesturePilot se integra con VoiceMode MCP existente para la parte de voz.

---

## Arquitectura del Sistema

### Vista General

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              USUARIO                                         │
│                         (de pie, gesticulando)                              │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    ▼                               ▼
            ┌─────────────┐                 ┌─────────────┐
            │   CÁMARA    │                 │  MICRÓFONO  │
            │   (USB/Web) │                 │             │
            └─────────────┘                 └─────────────┘
                    │                               │
                    ▼                               ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          GESTURE PILOT MCP                                   │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │                         GESTURE ENGINE                                  │ │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                 │ │
│  │  │   OpenCV     │  │  MediaPipe   │  │   Gesture    │                 │ │
│  │  │   Camera     │→ │   Hands      │→ │   Classifier │                 │ │
│  │  │   Capture    │  │   Detection  │  │              │                 │ │
│  │  └──────────────┘  └──────────────┘  └──────────────┘                 │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
│                                    │                                         │
│                                    ▼                                         │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │                         STATE MACHINE                                   │ │
│  │                                                                         │ │
│  │    ┌─────────┐    ✋     ┌──────────┐    ✊     ┌───────────┐          │ │
│  │    │  IDLE   │ ────────→ │ LISTENING│ ────────→ │ PROCESSING│          │ │
│  │    └─────────┘           └──────────┘           └───────────┘          │ │
│  │         ▲                                              │               │ │
│  │         │                    👍 / 👎                   │               │ │
│  │         └──────────────────────────────────────────────┘               │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
│                                    │                                         │
│                                    ▼                                         │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │                         MCP TOOLS                                       │ │
│  │  • get_gesture_state()     • trigger_action()                          │ │
│  │  • start_voice_mode()      • stop_voice_mode()                         │ │
│  │  • confirm_command()       • cancel_command()                          │ │
│  │  • get_available_gestures()                                            │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
                    ┌───────────────┴───────────────┐
                    ▼                               ▼
┌─────────────────────────────┐     ┌─────────────────────────────┐
│       VOICEMODE MCP         │     │        CLAUDE CODE          │
│   (maneja STT/TTS)          │     │    (recibe comandos)        │
│   github.com/mbailey/       │     │                             │
│   voicemode                 │     │                             │
└─────────────────────────────┘     └─────────────────────────────┘
```

---

## Gestos Soportados

### MVP (Minimum Viable Product)

| Gesto | Nombre | Acción | Descripción |
|:-----:|--------|--------|-------------|
| ✋ | `OPEN_PALM` | Activar escucha | Mano abierta, 5 dedos visibles. Activa el micrófono. |
| ✊ | `CLOSED_FIST` | Detener/Enviar | Puño cerrado. Detiene grabación y procesa. |
| 👍 | `THUMBS_UP` | Confirmar | Pulgar arriba. Confirma y ejecuta el comando. |
| 👎 | `THUMBS_DOWN` | Cancelar/Rehacer | Pulgar abajo. Cancela y permite re-grabar. |
| ✌️ | `PEACE` | Pausar sesión | Dos dedos en V. Pausa/resume la detección. |

### Futuros (Post-MVP)

| Gesto | Nombre | Acción |
|:-----:|--------|--------|
| 👆 | `POINT_UP` | Scroll arriba en terminal |
| 👇 | `POINT_DOWN` | Scroll abajo en terminal |
| 🤙 | `CALL_ME` | Activar modo dictado continuo |
| 🖐️➡️ | `SWIPE_RIGHT` | Siguiente sugerencia |
| 🖐️⬅️ | `SWIPE_LEFT` | Sugerencia anterior |

---

## Máquina de Estados

```
                                    START
                                      │
                                      ▼
                              ┌───────────────┐
                              │     IDLE      │
                              │  (esperando)  │
                              └───────┬───────┘
                                      │
                              detecta ✋ OPEN_PALM
                                      │
                                      ▼
                              ┌───────────────┐
              ┌───────────────│   LISTENING   │───────────────┐
              │               │  (grabando)   │               │
              │               └───────┬───────┘               │
              │                       │                       │
      detecta ✌️ PEACE         detecta ✊ FIST          timeout 30s
              │                       │                       │
              ▼                       ▼                       │
      ┌───────────────┐       ┌───────────────┐              │
      │    PAUSED     │       │  PROCESSING   │              │
      │  (en pausa)   │       │ (transcribe)  │              │
      └───────┬───────┘       └───────┬───────┘              │
              │                       │                       │
      detecta ✌️ PEACE                │                       │
              │               ┌───────┴───────┐               │
              │               ▼               ▼               │
              │       ┌─────────────┐ ┌─────────────┐         │
              │       │   CONFIRM   │ │   PREVIEW   │         │
              │       │  (👍 recib) │ │  (mostrando)│         │
              │       └──────┬──────┘ └──────┬──────┘         │
              │              │               │                │
              │              │       detecta 👍 o 👎          │
              │              │               │                │
              │              ▼               ▼                │
              │       ┌─────────────────────────────┐         │
              │       │         EXECUTING          │         │
              │       │    (enviando a Claude)     │         │
              │       └─────────────┬───────────────┘         │
              │                     │                         │
              │                     ▼                         │
              └────────────────► IDLE ◄───────────────────────┘
```

### Estados Detallados

| Estado | Descripción | Transiciones Posibles |
|--------|-------------|----------------------|
| `IDLE` | Sistema en espera, detectando gestos | → LISTENING (✋) |
| `LISTENING` | Micrófono activo, grabando audio | → PROCESSING (✊), → PAUSED (✌️), → IDLE (timeout) |
| `PAUSED` | Detección pausada temporalmente | → LISTENING (✌️) |
| `PROCESSING` | Transcribiendo audio con Whisper | → PREVIEW (auto) |
| `PREVIEW` | Mostrando transcripción al usuario | → EXECUTING (👍), → LISTENING (👎), → IDLE (timeout) |
| `EXECUTING` | Enviando comando a Claude Code | → IDLE (auto) |

---

## Stack Tecnológico

### Core

| Tecnología | Versión | Propósito |
|------------|---------|-----------|
| Python | 3.11+ | Lenguaje principal |
| `mcp` | latest | SDK para crear MCP servers |
| `asyncio` | stdlib | Operaciones asíncronas |
| `pydantic` | 2.x | Validación de datos y configuración |

### Visión por Computadora

| Tecnología | Propósito |
|------------|-----------|
| `opencv-python` | Captura de video de cámara |
| `mediapipe` | Detección de manos y landmarks |
| `numpy` | Procesamiento de arrays |

### Integración de Voz (Delegado a VoiceMode)

| Tecnología | Propósito |
|------------|-----------|
| VoiceMode MCP | STT/TTS (Whisper, etc.) |
| Hooks de Claude Code | Integración nativa |

### Utilidades

| Tecnología | Propósito |
|------------|-----------|
| `loguru` | Logging estructurado |
| `python-dotenv` | Variables de entorno |
| `typer` | CLI para scripts auxiliares |

---

## Estructura del Repositorio

```
gesture-pilot/
│
├── README.md                        # Este archivo
├── LICENSE                          # MIT License
├── pyproject.toml                   # Configuración del proyecto (Poetry/Hatch)
├── requirements.txt                 # Dependencias (pip)
├── .env.example                     # Variables de entorno de ejemplo
├── .gitignore                       # Archivos ignorados
│
├── src/
│   └── gesture_pilot/
│       ├── __init__.py              # Package init + version
│       ├── __main__.py              # Entry point: python -m gesture_pilot
│       ├── server.py                # MCP Server principal
│       ├── config.py                # Configuración con Pydantic
│       │
│       ├── gesture/                 # Módulo de detección de gestos
│       │   ├── __init__.py
│       │   ├── camera.py            # Manejo de cámara OpenCV
│       │   ├── detector.py          # Detección con MediaPipe
│       │   ├── classifier.py        # Clasificación de gestos
│       │   └── gestures.py          # Definiciones de gestos
│       │
│       ├── state/                   # Máquina de estados
│       │   ├── __init__.py
│       │   ├── machine.py           # StateMachine principal
│       │   ├── states.py            # Definición de estados
│       │   └── transitions.py       # Lógica de transiciones
│       │
│       ├── integration/             # Integraciones externas
│       │   ├── __init__.py
│       │   ├── voicemode.py         # Integración con VoiceMode MCP
│       │   └── hooks.py             # Hooks de Claude Code
│       │
│       └── tools/                   # Herramientas MCP expuestas
│           ├── __init__.py
│           └── mcp_tools.py         # Tools que Claude Code consume
│
├── tests/                           # Tests
│   ├── __init__.py
│   ├── conftest.py                  # Fixtures de pytest
│   ├── test_gesture/
│   │   ├── test_detector.py
│   │   └── test_classifier.py
│   ├── test_state/
│   │   └── test_machine.py
│   └── test_integration/
│       └── test_voicemode.py
│
├── scripts/                         # Scripts de utilidad
│   ├── calibrate.py                 # Calibración de gestos
│   ├── test_camera.py               # Verificar cámara
│   └── demo.py                      # Demo standalone
│
├── docs/                            # Documentación adicional
│   ├── INSTALLATION.md              # Guía de instalación detallada
│   ├── CONFIGURATION.md             # Opciones de configuración
│   ├── GESTURES.md                  # Guía de gestos
│   └── TROUBLESHOOTING.md           # Solución de problemas
│
└── assets/                          # Assets del proyecto
    ├── demo.gif                     # GIF de demostración
    └── architecture.png             # Diagrama de arquitectura
```

---

## MCP Tools Expuestas

### Tools Principales

```python
@mcp.tool()
async def get_gesture_state() -> GestureState:
    """
    Obtiene el estado actual del sistema de gestos.

    Returns:
        GestureState: {
            "current_state": "IDLE" | "LISTENING" | "PROCESSING" | ...,
            "last_gesture": "OPEN_PALM" | "CLOSED_FIST" | ...,
            "is_hand_detected": bool,
            "confidence": float,
            "timestamp": datetime
        }
    """

@mcp.tool()
async def get_available_gestures() -> list[GestureInfo]:
    """
    Lista todos los gestos disponibles y sus acciones.

    Returns:
        list[GestureInfo]: Lista de gestos con nombre, descripción y acción
    """

@mcp.tool()
async def trigger_action(action: str) -> ActionResult:
    """
    Dispara una acción manualmente (útil para testing).

    Args:
        action: "start_listening" | "stop_listening" | "confirm" | "cancel"

    Returns:
        ActionResult: Resultado de la acción
    """

@mcp.tool()
async def set_gesture_enabled(gesture_name: str, enabled: bool) -> bool:
    """
    Habilita o deshabilita un gesto específico.

    Args:
        gesture_name: Nombre del gesto (e.g., "THUMBS_UP")
        enabled: True para habilitar, False para deshabilitar
    """

@mcp.tool()
async def calibrate_gesture(gesture_name: str) -> CalibrationResult:
    """
    Inicia calibración para un gesto específico del usuario.

    Args:
        gesture_name: Gesto a calibrar

    Returns:
        CalibrationResult: Resultado con instrucciones y status
    """

@mcp.tool()
async def get_session_stats() -> SessionStats:
    """
    Obtiene estadísticas de la sesión actual.

    Returns:
        SessionStats: {
            "gestures_detected": int,
            "commands_executed": int,
            "session_duration": timedelta,
            "accuracy_rate": float
        }
    """
```

---

## Integración con VoiceMode MCP

### Arquitectura de Comunicación

```
┌─────────────────┐         ┌─────────────────┐         ┌─────────────────┐
│  GesturePilot   │ ──IPC──→│   VoiceMode     │ ──MCP──→│  Claude Code    │
│     MCP         │         │      MCP        │         │                 │
└─────────────────┘         └─────────────────┘         └─────────────────┘
        │                           │
        │    Unix Socket /          │
        │    HTTP localhost         │
        │                           │
        └───── Comandos: ───────────┘
              • start_recording
              • stop_recording
              • get_transcription
```

### Métodos de Integración

**Opción A: Hooks de Claude Code (Recomendada)**
```python
# GesturePilot envía eventos via hooks
async def on_gesture_detected(gesture: str):
    if gesture == "OPEN_PALM":
        # Trigger hook UserPromptSubmit con comando de voz
        await trigger_hook("start_voice_input")
```

**Opción B: Comunicación directa entre MCPs**
```python
# GesturePilot llama tools de VoiceMode
async def activate_voice():
    result = await voicemode_client.call_tool("start_recording")
    return result
```

**Opción C: Sistema de eventos compartido**
```python
# Ambos MCPs escuchan un event bus
event_bus.emit("gesture:open_palm")
# VoiceMode reacciona al evento
```

---

## Configuración

### Variables de Entorno

```bash
# .env

# Cámara
GESTURE_CAMERA_INDEX=0              # Índice de cámara (0 = default)
GESTURE_CAMERA_WIDTH=640            # Ancho de captura
GESTURE_CAMERA_HEIGHT=480           # Alto de captura
GESTURE_CAMERA_FPS=30               # Frames por segundo

# Detección
GESTURE_MIN_DETECTION_CONFIDENCE=0.7    # Confianza mínima para detectar mano
GESTURE_MIN_TRACKING_CONFIDENCE=0.5     # Confianza mínima para tracking
GESTURE_HOLD_TIME_MS=500                # Tiempo que debe mantenerse un gesto

# Estados
GESTURE_LISTENING_TIMEOUT_S=30      # Timeout en estado LISTENING
GESTURE_PREVIEW_TIMEOUT_S=10        # Timeout en estado PREVIEW

# Integración
VOICEMODE_SOCKET_PATH=/tmp/voicemode.sock   # Path del socket de VoiceMode
GESTURE_FEEDBACK_SOUND=true                  # Reproducir sonidos de feedback

# Debug
GESTURE_DEBUG_WINDOW=false          # Mostrar ventana de debug con landmarks
GESTURE_LOG_LEVEL=INFO              # Nivel de logging
```

### Configuración en Claude Code

```jsonc
// ~/.config/claude-code/settings.json (Linux)
// ~/Library/Application Support/claude-code/settings.json (macOS)

{
  "mcpServers": {
    "gesture-pilot": {
      "command": "python",
      "args": ["-m", "gesture_pilot"],
      "env": {
        "GESTURE_CAMERA_INDEX": "0",
        "GESTURE_DEBUG_WINDOW": "false",
        "GESTURE_LOG_LEVEL": "INFO"
      }
    },
    "voicemode": {
      "command": "voicemode",
      "args": ["--local"],
      "env": {
        "WHISPER_MODEL": "base"
      }
    }
  }
}
```

---

## Flujo de Uso Completo

### Escenario: Usuario programa de pie

```
┌────────────────────────────────────────────────────────────────────────────┐
│ PASO 1: Inicio                                                              │
├────────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│  Usuario: Abre terminal, ejecuta `claude`                                  │
│  Sistema: GesturePilot MCP inicia, cámara activa                          │
│  Estado:  IDLE (indicador verde en terminal)                              │
│                                                                            │
└────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ PASO 2: Activar voz                                                        │
├────────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│  Usuario: Levanta mano abierta ✋ frente a cámara                          │
│  Sistema: Detecta gesto OPEN_PALM                                         │
│           Reproduce beep de confirmación                                   │
│           Activa micrófono via VoiceMode                                  │
│  Estado:  LISTENING (indicador azul parpadeando)                          │
│                                                                            │
│  Terminal: [🎤 Escuchando... habla tu comando]                            │
│                                                                            │
└────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ PASO 3: Dictar comando                                                     │
├────────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│  Usuario: "Crea una función en Python que valide direcciones de email     │
│            usando expresiones regulares"                                   │
│  Sistema: VoiceMode captura audio                                         │
│           VAD detecta fin de habla                                        │
│  Estado:  LISTENING                                                       │
│                                                                            │
└────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ PASO 4: Finalizar grabación                                                │
├────────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│  Usuario: Cierra el puño ✊                                                │
│  Sistema: Detecta gesto CLOSED_FIST                                       │
│           Detiene grabación                                                │
│           Envía audio a Whisper para transcripción                        │
│  Estado:  PROCESSING (indicador amarillo)                                 │
│                                                                            │
│  Terminal: [⏳ Procesando audio...]                                        │
│                                                                            │
└────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ PASO 5: Confirmar transcripción                                            │
├────────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│  Sistema: Muestra transcripción en terminal                               │
│  Estado:  PREVIEW                                                         │
│                                                                            │
│  Terminal: ┌──────────────────────────────────────────────────────────┐   │
│            │ 📝 Transcripción:                                        │   │
│            │ "Crea una función en Python que valide direcciones de   │   │
│            │  email usando expresiones regulares"                     │   │
│            │                                                          │   │
│            │ 👍 Confirmar  │  👎 Re-grabar  │  ⏱️ Timeout: 10s       │   │
│            └──────────────────────────────────────────────────────────┘   │
│                                                                            │
│  Usuario: Hace pulgar arriba 👍                                           │
│  Sistema: Detecta gesto THUMBS_UP                                         │
│                                                                            │
└────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ PASO 6: Ejecutar                                                           │
├────────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│  Sistema: Envía prompt a Claude Code                                      │
│  Estado:  EXECUTING → IDLE                                                │
│                                                                            │
│  Terminal: [Claude Code procesando...]                                    │
│                                                                            │
│            ```python                                                       │
│            import re                                                       │
│                                                                            │
│            def validate_email(email: str) -> bool:                        │
│                pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]..  │
│                return bool(re.match(pattern, email))                       │
│            ```                                                             │
│                                                                            │
│  Estado:  IDLE (listo para siguiente comando)                             │
│                                                                            │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## Requisitos del Sistema

### Hardware Mínimo

| Componente | Requisito | Recomendado |
|------------|-----------|-------------|
| CPU | Cualquier x64 con AVX | Intel i5/AMD Ryzen 5+ |
| RAM | 4 GB | 8 GB+ |
| Cámara | 480p USB/integrada | 720p+ con buen bajo luz |
| Micrófono | Cualquiera | Direccional o headset |
| GPU | No requerida | NVIDIA para Whisper acelerado |

### Software

| Requisito | Versión |
|-----------|---------|
| Python | 3.11+ |
| pip | 21.0+ |
| Claude Code | Latest |
| VoiceMode MCP | Latest (opcional pero recomendado) |

### Dependencias del Sistema Operativo

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install -y \
    python3-dev \
    python3-pip \
    libgl1-mesa-glx \
    libglib2.0-0 \
    v4l-utils           # Para verificar cámaras
```

**macOS:**
```bash
brew install python@3.11
# Permisos de cámara se solicitan automáticamente
```

**Windows (WSL2):**
```bash
# En WSL2, necesitas pasar la cámara USB
# Instalar usbipd-win en Windows
# Luego en WSL:
sudo apt install linux-tools-generic hwdata
```

---

## Instalación

### Paso 1: Clonar repositorio

```bash
git clone https://github.com/tu-usuario/gesture-pilot.git
cd gesture-pilot
```

### Paso 2: Crear entorno virtual

```bash
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# o
.venv\Scripts\activate     # Windows
```

### Paso 3: Instalar dependencias

```bash
pip install -e .
# o con dependencias de desarrollo
pip install -e ".[dev]"
```

### Paso 4: Verificar cámara

```bash
python scripts/test_camera.py
```

### Paso 5: Configurar Claude Code

```bash
# Agregar a settings.json
claude config set mcpServers.gesture-pilot.command "python"
claude config set mcpServers.gesture-pilot.args '["-m", "gesture_pilot"]'
```

### Paso 6: (Opcional) Instalar VoiceMode

```bash
pip install voicemode-mcp
# Configurar en Claude Code
```

---

## Fases de Desarrollo

### Fase 1: Foundation (Semana 1)
- [x] Crear estructura del repositorio
- [ ] Configurar pyproject.toml con dependencias
- [ ] Implementar MCP server skeleton
- [ ] Tool básica de health check
- [ ] Tests de infraestructura

### Fase 2: Camera & Detection (Semana 2)
- [ ] Integrar OpenCV para captura de cámara
- [ ] Implementar MediaPipe Hands
- [ ] Detectar presencia de mano
- [ ] Extraer landmarks de dedos
- [ ] Tests de detección

### Fase 3: Gesture Classification (Semana 3)
- [ ] Implementar clasificador de gestos MVP
- [ ] Gestos: OPEN_PALM, CLOSED_FIST, THUMBS_UP, THUMBS_DOWN
- [ ] Lógica de "hold time" (mantener gesto X ms)
- [ ] Tests de clasificación

### Fase 4: State Machine (Semana 4)
- [ ] Implementar máquina de estados
- [ ] Estados: IDLE, LISTENING, PROCESSING, PREVIEW, EXECUTING
- [ ] Transiciones basadas en gestos
- [ ] Timeouts y manejo de errores
- [ ] Tests de estados

### Fase 5: MCP Integration (Semana 5)
- [ ] Exponer tools MCP completas
- [ ] Integración con VoiceMode MCP
- [ ] Hooks de Claude Code
- [ ] Feedback visual/sonoro
- [ ] Tests de integración

### Fase 6: Polish & Documentation (Semana 6)
- [ ] Script de calibración personalizada
- [ ] Documentación completa
- [ ] Demo GIF/video
- [ ] CI/CD con GitHub Actions
- [ ] Release v1.0.0

---

## Roadmap Post-MVP

### v1.1 - Gestos Avanzados
- Gestos de swipe (izquierda/derecha)
- Scroll con índice arriba/abajo
- Gesto de "zoom" (pinch)

### v1.2 - Personalización
- Calibración por usuario
- Gestos personalizados
- Perfiles guardados

### v1.3 - Feedback Visual
- Overlay en pantalla mostrando gesto detectado
- Indicadores de estado visuales
- Mini ventana de preview de cámara

### v2.0 - Multi-Modal
- Integración con eye-tracking
- Comandos combinados (gesto + voz simultáneo)
- Soporte multi-cámara

---

## Contribuir

1. Fork el repositorio
2. Crea una rama: `git checkout -b feature/mi-feature`
3. Commit cambios: `git commit -am 'Add: mi feature'`
4. Push: `git push origin feature/mi-feature`
5. Abre un Pull Request

---

## Licencia

MIT License - ver [LICENSE](LICENSE)

---

## Agradecimientos

- [MediaPipe](https://mediapipe.dev/) - Detección de manos
- [VoiceMode MCP](https://github.com/mbailey/voicemode) - Integración de voz
- [Claude Code](https://claude.ai/code) - El mejor coding assistant
- [MCP Protocol](https://modelcontextprotocol.io/) - El estándar que hace esto posible

---

## Links

- **Repositorio**: https://github.com/tu-usuario/gesture-pilot
- **Issues**: https://github.com/tu-usuario/gesture-pilot/issues
- **Documentación**: https://gesture-pilot.dev (próximamente)

---

<p align="center">
  <b>GesturePilot</b> - Programa con las manos, no en el teclado
</p>
