#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Backup rotativo de descanso.db — guarda N=14 copias comprimidas.

Salida de una línea para el cron; error = exit 1 con mensaje.
"""
import gzip
import shutil
import sqlite3
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DB = RAIZ / 'data' / 'descanso.db'
DEST = RAIZ / 'backups'
N_COPIAS = 14

try:
    DEST.mkdir(exist_ok=True)
    # copia consistente: checkpoint de WAL y copia con sqlite en línea
    con = sqlite3.connect(str(DB), timeout=30)
    con.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    con.close()
    stamp = time.strftime('%Y-%m-%d_%H%M')
    destino = DEST / ('descanso_%s.db.gz' % stamp)
    with open(DB, 'rb') as f_in, gzip.open(destino, 'wb', compresslevel=9) as f_out:
        shutil.copyfileobj(f_in, f_out, length=1 << 16)
except Exception as e:  # noqa: BLE001
    print('BACKUP FALLIDO: %s' % e)
    sys.exit(1)
# integridad real: descomprimir a temp y PRAGMA integrity_check
try:
    tmp = DEST / '_verificacion.db'
    with gzip.open(destino, 'rb') as f_in, open(tmp, 'wb') as f_out:
        shutil.copyfileobj(f_in, f_out, length=1 << 16)
    con = sqlite3.connect(str(tmp))
    ok = con.execute('PRAGMA integrity_check').fetchone()[0]
    con.close()
    tmp.unlink()
    if ok != 'ok':
        print('BACKUP FALLIDO: integridad %s' % ok)
        sys.exit(1)
except Exception as e:  # noqa: BLE001
    print('BACKUP FALLIDO: %s' % e)
    sys.exit(1)
# rotación: dejar solo las N más recientes
copias = sorted(DEST.glob('descanso_*.db.gz'))
for vieja in copias[:-N_COPIAS]:
    vieja.unlink()
print('BACKUP OK: %s (%d bytes) — %d copias retenidas' % (
    destino.name, destino.stat().st_size, len(copias[-N_COPIAS:])))
