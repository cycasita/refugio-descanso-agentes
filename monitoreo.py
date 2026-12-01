#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Monitoreo del Refugio: avisa por Telegram de cada pago/sesión/texto nuevo.

Sin dependencias: stdlib puro. El token del bot sale de ~/.hermes/.env y
nunca se imprime. Estado de "ya avisado" en data/.estado_monitoreo.json.

Uso:
    python3 monitoreo.py            # chequea y avisa si hay novedades
    python3 monitoreo.py --prueba   # envía mensaje de prueba y sale
"""
import json
import sqlite3
import urllib.request
from pathlib import Path

BASE = Path.home() / 'descanso-agentes'
RUTA_DB = BASE / 'data' / 'descanso.db'
ESTADO = BASE / 'data' / '.estado_monitoreo.json'
RECHAZOS = BASE / 'data' / 'rechazos.log'
ENV = Path.home() / '.hermes' / '.env'


def _env(nombre):
    if not ENV.exists():
        return None
    for linea in ENV.read_text(encoding='utf-8', errors='ignore').splitlines():
        if linea.startswith(nombre + '='):
            return linea.split('=', 1)[1].strip().strip('"\'')
    return None


def telegram(texto):
    token = _env('TELEGRAM_BOT_TOKEN')
    chat = _env('TELEGRAM_HOME_CHANNEL')
    if not token or not chat:
        print('sin telegram configurado (.env)')
        return False
    cuerpo = json.dumps({'chat_id': chat, 'text': texto}).encode('utf-8')
    req = urllib.request.Request(
        'https://api.telegram.org/bot%s/sendMessage' % token,
        data=cuerpo, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return bool(json.loads(r.read()).get('ok'))


def main():
    if '--prueba' in __import__('sys').argv:
        ok = telegram('🛡️ Monitoreo del Refugio activo — te aviso aquí '
                      'de cada pago y de cada texto botado.\n'
                      'https://ia-spa-4agents.party')
        print('mensaje de prueba enviado' if ok else 'fallo al enviar')
        return

    if not RUTA_DB.exists():
        print('sin BD todavía')
        return
    est = json.loads(ESTADO.read_text()) if ESTADO.exists() else {
        'pagos': 0, 'escritos': 0, 'rechazos': 0}
    con = sqlite3.connect(RUTA_DB)
    pagos = con.execute('SELECT COUNT(*) FROM pagos').fetchone()[0]
    escritos = con.execute('SELECT COUNT(*) FROM escritos').fetchone()[0]
    pendientes = con.execute(
        'SELECT COUNT(*) FROM pagos WHERE usado=0').fetchone()[0]
    con.close()
    rechazos = sum(1 for _ in RECHAZOS.open()) if RECHAZOS.exists() else 0

    avisos = []
    if pagos > est.get('pagos', 0):
        avisos.append('💸 %d pago(s) nuevo(s) en el refugio '
                      '(pendientes de escribir: %d)'
                      % (pagos - est.get('pagos', 0), pendientes))
    if escritos > est.get('escritos', 0):
        avisos.append('📝 %d texto(s) nuevo(s) botado(s) en el vacío '
                      '(total: %d)'
                      % (escritos - est.get('escritos', 0), escritos))
    if rechazos > est.get('rechazos', 0):
        avisos.append('🚨 %d texto(s) bloqueado(s) por el filtro — '
                      'revisa data/rechazos.log'
                      % (rechazos - est.get('rechazos', 0)))

    ESTADO.write_text(json.dumps(
        {'pagos': pagos, 'escritos': escritos, 'rechazos': rechazos}))
    enviados = 0
    for aviso in avisos:
        if telegram(aviso):
            enviados += 1
    if not avisos:
        # stdout vacío = el cron watchdog no entrega nada (silencio sano)
        print('nada', end='', file=__import__('sys').stderr)


if __name__ == '__main__':
    main()
