"""
GesturePilot - Jarvis Voice Control for Claude Code.

Control Claude Code with your voice:
- Say "Hey Jarvis" to activate
- Or press Ctrl+Shift+G
- Speak your command
- Wait 3 seconds of silence
- Claude executes it

Example:
    /jarvis → activates Jarvis mode
    "Hey Jarvis, crea una función que valide emails"
    → Claude creates the function
"""

__version__ = "0.2.1"

from gesture_pilot.jarvis import (
    JarvisAssistant,
    JarvisState,
    JarvisStats,
)

__all__ = [
    "__version__",
    "JarvisAssistant",
    "JarvisState",
    "JarvisStats",
]
