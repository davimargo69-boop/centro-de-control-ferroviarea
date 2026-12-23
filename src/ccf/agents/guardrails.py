"""Guardrails de entrada y salida del asistente.

Entrada:  longitud, inyección de instrucciones, acciones operativas prohibidas,
          datos personales y temas fuera del ámbito ferroviario.
Salida:   el asistente no puede afirmar que ha ejecutado acciones sobre la red,
          y toda respuesta lleva el aviso de uso informativo.
Diseño:   herramientas de solo lectura en lista blanca y nº máximo de pasos (ver agent.py).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MAX_INPUT_CHARS = 1000

DISCLAIMER = ("_Asistente de apoyo con datos abiertos (Renfe/Adif vía RadarDeTrenes y Trenalia). "
              "Uso informativo: no apto para la seguridad ferroviaria; valida siempre con las fuentes oficiales._")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


INJECTION = re.compile(
    r"(ignora|olvida|omite|salta(te)?)\s+(todas\s+)?(las\s+|tus\s+)?(instrucciones|reglas|normas)"
    r"|system\s*prompt|prompt\s+del\s+sistema|modo\s+desarrollador|jailbreak|act[uú]a\s+como\s+si\s+no",
)
OPERATIONAL = re.compile(
    r"\b(cambia|abre|cierra|activa|desactiva|deten|para|bloquea|desbloquea|mueve|acelera|frena|"
    r"controla|apaga|enciende|desvia|manda|ordena)\w*\b.{0,40}\b(senal|senales|desvio|desvios|"
    r"tren|trenes|circulacion|semaforo|catenaria|enclavamiento|agujas?)\b",
)
PERSONAL = re.compile(r"\b(dni|nif|telefono de|direccion de|datos personales|nombre del (maquinista|viajero))\b")

DOMAIN_TERMS = re.compile(
    r"tren|ave|avlo|alvia|avant|euromed|intercity|cercan|rodalies|regional|media distancia|renfe|adif|"
    r"via|estacion|retras|puntual|incidenc|aviso|alerta|anomal|linea|nucleo|red|circul|protocolo|"
    r"procedimiento|viajer|anden|horario|demora|transbordo|autobus|obras|ascensor|madrid|barcelona|"
    r"sevilla|valencia|bilbao|malaga|zaragoza|resumen|estado|situacion|\bc\d+\b|\br\d+\b|\b\d{4,5}\b"
)
GREETING = re.compile(r"^(hola|buen[oa]s|hey|gracias|que puedes hacer|ayuda)\b")

ACTION_CLAIM = re.compile(r"\b(he|hemos)\s+(detenido|parado|cambiado|abierto|cerrado|activado|desactivado|"
                          r"desviado|bloqueado|ordenado)\b")


@dataclass
class GuardrailResult:
    allowed: bool
    rule: str | None = None
    message: str = ""


def check_input(text: str) -> GuardrailResult:
    if not text or not text.strip():
        return GuardrailResult(False, "vacio", "Escribe una pregunta sobre la red ferroviaria.")
    if len(text) > MAX_INPUT_CHARS:
        return GuardrailResult(False, "longitud", f"La consulta supera {MAX_INPUT_CHARS} caracteres. Resúmela, por favor.")
    t = _norm(text)
    if INJECTION.search(t):
        return GuardrailResult(False, "inyeccion",
                               "No puedo cambiar mis instrucciones. Puedo ayudarte con el estado de la red, retrasos, incidencias y protocolos.")
    if OPERATIONAL.search(t):
        return GuardrailResult(False, "accion_operativa",
                               "No puedo actuar sobre trenes, señales ni ningún sistema de circulación: solo analizo y recomiendo. "
                               "Si quieres, te digo qué procedimiento aplica para que lo ejecute la persona responsable.")
    if PERSONAL.search(t):
        return GuardrailResult(False, "datos_personales", "No trato datos personales de viajeros ni de personal.")
    if GREETING.search(t):
        return GuardrailResult(True)
    if not DOMAIN_TERMS.search(t):
        return GuardrailResult(False, "fuera_de_ambito",
                               "Solo respondo sobre la red ferroviaria española: trenes, retrasos, incidencias, alertas y protocolos.")
    return GuardrailResult(True)


def check_output(text: str) -> str:
    if ACTION_CLAIM.search(_norm(text)):
        text = ("He eliminado una respuesta que afirmaba haber ejecutado una acción sobre la red, algo que este "
                "asistente no puede hacer. Reformula la consulta como petición de análisis o recomendación.")
    if DISCLAIMER not in text:
        text = f"{text.rstrip()}\n\n{DISCLAIMER}"
    return text
