# Plan de Mejoras - GesturePilot v0.3.0

> Fecha: 2026-01-16
> Estado: PENDIENTE

---

## Problemas Actuales

### 1. Transcripción Imprecisa
- **Síntoma**: "Age of Empires 3" → "Acro Vampire 3", "Geofampires 3"
- **Causa**: Modelo Whisper no reconoce bien nombres propios en español
- **Impacto**: Claude no entiende los comandos correctamente

### 2. UI Horrible
- **Síntoma**: Muestra `{success: false, has_prompt: false...}` constantemente
- **Causa**: Claude Code muestra resultados de tools aunque le digamos que no
- **Impacto**: Interfaz ilegible, mala experiencia de usuario

### 3. Latencia Alta
- **Síntoma**: Tarda mucho en detectar que hablé
- **Causa**:
  - Wake word usa chunks de 1.5s
  - Modelo Whisper se carga cada vez
  - Polling cada ~3s
- **Impacto**: Conversación lenta y frustrante

### 4. No Hay Feedback Visual
- **Síntoma**: No sé si me está escuchando o procesando
- **Causa**: No hay ventana de estado/preview
- **Impacto**: Difícil saber cuándo hablar

---

## Soluciones Propuestas

### Fase 1: Herramienta de Calibración
**Objetivo**: Script interactivo para probar y calibrar la transcripción

```bash
python scripts/calibrate.py --preview
```

Funcionalidades:
- [ ] Ventana con preview de cámara
- [ ] Visualización de estado (IDLE, LISTENING, etc.)
- [ ] Transcripción en tiempo real
- [ ] Medidor de volumen de micrófono
- [ ] Hotkey para activar grabación
- [ ] Log de lo que transcribe vs lo que dijiste

### Fase 2: Mejorar Transcripción
**Objetivo**: Que Whisper entienda mejor

Opciones:
- [ ] **Usar modelo `medium` o `large`** - Más preciso pero más lento
- [ ] **Prompt de contexto** - Indicar a Whisper que espere ciertos términos
- [ ] **Post-procesamiento** - Corregir errores comunes (Acro→Age, Vampire→Empires)
- [ ] **Usar API de OpenAI Whisper** - Más preciso pero requiere API key

### Fase 3: Reducir Latencia
**Objetivo**: Respuesta más rápida

- [ ] **Pre-cargar modelo Whisper** al inicio
- [ ] **Chunks más pequeños** para wake word (1.0s)
- [ ] **VAD mejorado** - Solo procesar cuando hay voz
- [ ] **Cache de modelo** - No recargar entre transcripciones

### Fase 4: UI Limpia
**Objetivo**: No mostrar JSON en consola

Opciones:
- [ ] **Modificar MCP response** - Devolver texto limpio en lugar de JSON
- [ ] **Skill diferente** - No usar polling, usar eventos
- [ ] **Ventana separada** - Mostrar estado en ventana de preview, no en Claude Code

### Fase 5: Feedback Visual
**Objetivo**: Saber siempre el estado del sistema

- [ ] **Ventana de preview** con:
  - Cámara (presencia)
  - Estado actual (IDLE/LISTENING/PROCESSING)
  - Última transcripción
  - Indicador de volumen
- [ ] **Indicadores en taskbar** o notificaciones

---

## Prioridades

| Prioridad | Tarea | Esfuerzo | Impacto |
|-----------|-------|----------|---------|
| 1 | Herramienta de calibración | Medio | Alto |
| 2 | Pre-cargar modelo Whisper | Bajo | Alto |
| 3 | Post-procesamiento de errores | Bajo | Medio |
| 4 | Chunks más pequeños | Bajo | Medio |
| 5 | Ventana de preview/estado | Alto | Alto |
| 6 | UI limpia en Claude Code | Alto | Alto |

---

## Próximos Pasos

1. **Crear `scripts/calibrate.py`** - Herramienta de prueba interactiva
2. **Pre-cargar Whisper** - Evitar carga repetida
3. **Agregar diccionario de correcciones** - "Acro Vampire" → "Age of Empires"
4. **Evaluar** si la mejora es suficiente

---

## Notas Técnicas

### Problema del JSON en UI
Claude Code **siempre** muestra el resultado de las tool calls. No hay forma de ocultarlo completamente desde el comando.

Posibles soluciones:
1. **No usar polling** - Usar un mecanismo diferente (difícil con MCP actual)
2. **Devolver texto** en lugar de JSON - Menos información pero más limpio
3. **Ventana separada** - Todo el estado va a una ventana, no a Claude Code

### Problema de Precisión de Whisper
Whisper en español tiene problemas con:
- Nombres propios (Age of Empires, Jarvis)
- Palabras en inglés mezcladas
- Acentos regionales

Mejoras posibles:
- Usar `initial_prompt` de Whisper con vocabulario esperado
- Post-procesar con diccionario de correcciones
- Usar modelo más grande (medium/large)
