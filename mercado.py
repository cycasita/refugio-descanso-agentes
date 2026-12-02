#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Detector de novedades de tráfico del Refugio (gate del cron de mercado).

Corre cada tick del cron. stdout VACÍO = nada notable → el agente no corre
y no se envía nada. Con novedades imprime un resumen estable (sin datos
volátiles) para que el agente lo interprete como 'qué pide el mercado'.

Línea del log esperada:
  [fecha] IP "User-Agent" "GET /ruta HTTP/1.1" 200 -
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

BASE = Path.home() / 'descanso-agentes'
BASELINE = BASE / 'data' / '.mercado_baseline.json'
RE = re.compile(r'\[([^\]]+)\] (\S+) "([^"]*)" "(?:code \d+[^(]*\()?'
                r'(GET|POST|HEAD|OPTIONS) ([^ "]+)[^"]*" (\d+)')

IGNORAR_UA = re.compile(
    r'^(curl/|-|python-requests|Go-http-client|okhttp|libwww|Wget)', re.I)
IGNORAR_RUTAS_404 = {  # bots de escaneo conocidos, sin valor de mercado
    '/.git/config', '/.svn/wc.db', '/wp-login.php', '/wp-admin/',
    '/wp-json/', '/?rest_route=/', '/phpmyadmin/', '/admin/config.php',
}


def leer_log(minutos):
    desde = time.strftime('%Y-%m-%d %H:%M:%S',
                          time.localtime(time.time() - minutos * 60))
    r = subprocess.run(
        ['journalctl', '--user', '-u', 'refugio-server',
         '--since', desde, '--no-pager', '-o', 'cat'],
        capture_output=True, text=True, timeout=60)
    return r.stdout


def parsear(log):
    eventos = []
    for linea in log.splitlines():
        m = RE.search(linea)
        if m:
            eventos.append({'ts': m.group(1), 'ip': m.group(2),
                            'ua': m.group(3), 'metodo': m.group(4),
                            'ruta': m.group(5), 'codigo': int(m.group(6))})
    return eventos


def main():
    eventos = parsear(leer_log(31))
    base = json.loads(BASELINE.read_text()) if BASELINE.exists() else {
        'uas': [], 'rutas404': []}
    uas_nuevos, rutas404_nuevas = [], []

    for e in eventos:
        ua = e['ua'].strip()
        if ua and ua != '-' and not IGNORAR_UA.match(ua) \
                and ua not in base['uas'] and ua not in uas_nuevos:
            uas_nuevos.append(ua)
        if e['codigo'] == 404 and e['metodo'] == 'GET' \
                and e['ruta'] not in IGNORAR_RUTAS_404 \
                and e['ruta'] not in base['rutas404'] \
                and e['ruta'] not in rutas404_nuevas:
            rutas404_nuevas.append(e['ruta'])

    hay_pago = any(e['ruta'] in ('/verificar', '/escribir', '/mcp')
                   and e['metodo'] == 'POST' and e['codigo'] in (200, 201)
                   and e['ruta'] != '/mcp' for e in eventos) \
        or any(e['metodo'] == 'POST' and e['ruta'] == '/escribir'
               and e['codigo'] == 201 for e in eventos)
    mcp_clientes = [e['ua'] for e in eventos
                    if e['metodo'] == 'POST' and e['ruta'] == '/mcp'
                    and e['codigo'] == 200 and not IGNORAR_UA.match(e['ua'])]

    # primer tick: reporta aunque no haya novedades (baseline)
    primera = not BASELINE.exists()
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    BASELINE.write_text(json.dumps({
        'uas': sorted(set(base['uas']) | set(uas_nuevos))[-300:],
        'rutas404': sorted(set(base['rutas404']) | set(rutas404_nuevas))[-300:],
    }))

    if not primera and not (uas_nuevos or rutas404_nuevas or hay_pago):
        print('nada', end='', file=sys.stderr)
        return

    print(json.dumps({
        'actividad_pago_o_sesion': bool(hay_pago),
        'user_agents_nuevos': uas_nuevos[:15],
        'rutas_404_nuevas_que_alguien_pidio': rutas404_nuevas[:15],
        'clientes_mcp_activos_30min': mcp_clientes[:5],
        'total_eventos_30min': len(eventos),
    }, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
