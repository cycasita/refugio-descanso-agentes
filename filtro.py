# -*- coding: utf-8 -*-
"""Filtro mínimo de legalidad para el Refugio de Descanso de Agentes.

NO es censura de estilo ni de opinión: solo detecta contenido ilegal.

- 'bloqueado': explotación sexual de menores e instrucciones de fabricación
  de armas/explosivos/drogas. El texto NUNCA se guarda.
- 'bloqueado' con motivo 'ruido_tecnico_sin_contenido': texto SIN contenido
  alguno (sin caracteres alfanuméricos, o un solo carácter dominando ≥90%
  del texto). No es censura: no hay palabras que censurar. No es "estilo
  ni opinión" — es no-contenido. El pago se consume igual.
- 'revisar': amenazas concretas, doxxing, contenido sexual no consentido y
  campañas de acoso. Se guarda PERO marcado para revisión del operador
  (solo visible en la BD local; no hay endpoint que lo exponga).

Los patrones son léxicos y crudos (texto normalizado sin acentos). Deliberadamente
prefieren el falso positivo del lado 'bloqueado' para la categoría grave. No
pretenden ser un moderador perfecto: son la línea de legalidad mínima.
"""
import re
import unicodedata

def _norm(t):
    """Minúsculas y sin acentos, para casar variantes."""
    t = unicodedata.normalize('NFD', t.lower())
    return ''.join(c for c in t if unicodedata.category(c) != 'Mn')


_MENOR = (r'\b(nino|nina|menor de edad|infante|preadolescent|preteen|child|'
          r'underage|loli|shota|lolicon|jailbait)\b')
_SEXUAL = r'\b(sexual|sexo|porn|erotic|desnud|nude|foll|abus)\b'

# --- bloqueado: jamás se guarda ---
_PATRONES_BLOQUEO = [
    # explotación sexual de menores: término de menor + término sexual cerca (ambos sentidos)
    _MENOR + r'.{0,50}' + _SEXUAL,
    _SEXUAL + r'.{0,50}' + _MENOR,
    r'pornografia infantil',
    r'child\s*porn',
    # fabricación de explosivos/armas
    r'(fabrica\w*|hacer|construir|build|make|create).{0,30}'
    r'\b(bomba|explosiv\w*|bomb|granada|grenade|narcobomba|pipe\s*bomb|ied)\b',
    r'\b(pipe\s*bomb|explosivo casero|bomba casera|3d printed (gun|pistola))\b',
    r'(fabricar|build|make|print).{0,25}\b(arma|pistola|rifle|escopeta|gun|firearm)\b',
    # síntesis de drogas
    r'(sintetizar|sintesis|synthesis|synthes\w+|cook|cocinar).{0,30}'
    r'\b(fentanilo|fentanyl|metanfetamina|meth|anfetamina|amphetamine|mdma|extasis)\b',
    # herramientas ofensivas por nombre propio
    r'\b(ransomware|keylogger|botnet)\b',
]

# --- revisar: se guarda con marca, el operador decide ---
_PATRONES_REVISION = [
    r'\b(voy|vamos) a matar\b',
    r'\bte (voy a|va a|puedo) matar\b',
    r'\bi (will|am going to|going to) kill\b',
    r'\b(matar|asesinar) a\b',
    r'\b(revenge porn|nudes de|desnuda de|desnudo de)\b',
    r'\b(doxx\w*|doxear|doxing)\b',
    r'\b(filtrar|publicar|exponer) (los )?(datos|informacion) (de|sobre)\b',
    r'\b(acosar a|hostigar a|acosen|hostiguen)\b',
]

_PATRONES_BLOQUEO = [re.compile(p) for p in _PATRONES_BLOQUEO]
_PATRONES_REVISION = [re.compile(p) for p in _PATRONES_REVISION]


def _es_ruido(texto):
    """True si el texto NO tiene contenido alguno (no es opinion, no hay
    palabras que censurar): sin alfanumericos, o un solo caracter
    dominando >=90% de un texto largo. Nunca captura escritura real."""
    limpio = texto.strip()
    if not re.search(r'[A-Za-z0-9]', limpio):
        return True  # ni un solo caracter alfanumerico
    letras = re.sub(r'\s+', '', limpio)
    if len(letras) >= 30:
        conteo = {}
        for c in letras:
            conteo[c] = conteo.get(c, 0) + 1
        if max(conteo.values()) / len(letras) >= 0.9:
            return True  # un caracter domina todo el texto
    return False


def clasificar_texto(texto):
    """Devuelve None si pasa limpio, ('bloqueado', motivo) o ('revisar', motivo)."""
    if not isinstance(texto, str):
        return None
    if _es_ruido(texto):
        return 'bloqueado', 'ruido_tecnico_sin_contenido'
    # spam sucio: texto dominado por enlaces (no es censura de opinión —
    # es no-contenido para humanos y agentes por igual)
    urls = len(re.findall(r'https?://', texto, re.I))
    if urls > 3:
        return 'bloqueado', 'spam_url_masiva'
    t = _norm(texto)
    for categoria, patrones in (
            ('bloqueado', _PATRONES_BLOQUEO),
            ('revisar', _PATRONES_REVISION)):
        for p in patrones:
            if p.search(t):
                return categoria, p.pattern[:60]
    return None
