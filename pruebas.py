#!/usr/bin/env python3
"""
pruebas.py — Reproduce automáticamente las 11 pruebas del enunciado.

Para cada prueba: detiene el monitor, restablece el laboratorio, inicia el
monitor (con la configuración de la prueba), ejecuta la acción con los
tiempos indicados, captura el fragmento de log y mide el tiempo hasta la alerta.
Solo edita, renombra y borra archivos de laboratorio.

Uso:  python pruebas.py            (las 11)
      python pruebas.py 3 7        (solo algunas)
Salida: resultados/tabla_pruebas.md y resultados/prueba_NN.log
"""
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
LAB = (BASE / CONFIG["directorio"]).resolve()
LOG = (BASE / CONFIG["log"]).resolve()
SENUELO = LAB / CONFIG["senuelo"]
SALIDA = BASE / "resultados"
COMUNES = sorted(p.name for p in LAB.glob("[0-9][0-9]_*")) if LAB.exists() else []


def monitor(*args):
    return subprocess.run([sys.executable, str(BASE / "monitor.py"), *args],
                          capture_output=True, text=True)


def modificar(nombre, n=0):
    """Edición real: agrega una línea distinta (cambia el hash). Devuelve la hora previa."""
    hora = datetime.now()
    with open(LAB / nombre, "a", encoding="utf-8") as f:
        f.write(f"edición de prueba {n} {time.time()}\n")
    return hora


def editar_legitimo(nombre):
    """Prueba 11: corrección legítima (texto legible, como haría un usuario)."""
    ruta, hora = LAB / nombre, datetime.now()
    ruta.write_text(ruta.read_text(encoding="utf-8") + "Revisado por Administración - 2026\n",
                    encoding="utf-8")
    return hora


def con_hora(accion):
    """Toma la hora y después ejecuta la acción (renombrar, borrar)."""
    hora = datetime.now()
    accion()
    return hora


def en_tiempos(segundos, accion):
    """Ejecuta accion(i) en los segundos indicados (desde 0). Devuelve la hora de la última."""
    inicio = time.monotonic()
    for i, t in enumerate(segundos):
        time.sleep(max(0, inicio + t - time.monotonic()))
        ultima = accion(i)
    return ultima


# (n, acción, nivel esperado, opciones del monitor, función, archivo que debe disparar la alerta)
PRUEBAS = [
    (1, "Iniciar en segundo plano y modificar un archivo común", "BAJO", [],
     lambda: modificar(COMUNES[0]), None),
    (2, "Modificar un mismo archivo 6 veces en 5 s", "BAJO", [],
     lambda: en_tiempos([0, 1, 2, 3, 4, 5], lambda i: modificar(COMUNES[0], i)), None),
    (3, "Modificar 5 archivos distintos en 4 s", "MEDIO", [],
     lambda: en_tiempos([0, 1, 2, 3, 4], lambda i: modificar(COMUNES[i])), 4),
    (4, "Modificar 5 archivos distintos con 11 s entre cada uno", "BAJO", [],
     lambda: en_tiempos([0, 11, 22, 33, 44], lambda i: modificar(COMUNES[i])), None),
    (5, "Umbral = 1; modificar un archivo común", "MEDIO", ["--umbral", "1"],
     lambda: modificar(COMUNES[0]), 0),
    (6, "Umbral 3 / ventana 5 s; 3 archivos en 4 s (s 0, 2, 4)", "MEDIO",
     ["--umbral", "3", "--ventana", "5"],
     lambda: en_tiempos([0, 2, 4], lambda i: modificar(COMUNES[i])), 2),
    (7, "Umbral 3 / ventana 5 s; 3 archivos en s 0, 3 y 7", "BAJO",
     ["--umbral", "3", "--ventana", "5"],
     lambda: en_tiempos([0, 3, 7], lambda i: modificar(COMUNES[i])), None),
    (8, "Modificar el contenido del señuelo", "ALTO", [],
     lambda: modificar(SENUELO.name), "senuelo"),
    (9, "Cambiar el nombre del señuelo", "ALTO", [],
     lambda: con_hora(lambda: SENUELO.rename(SENUELO.with_name(SENUELO.name + ".bak"))),
     "senuelo"),
    (10, "Eliminar el señuelo", "ALTO", [],
     lambda: con_hora(SENUELO.unlink), "senuelo"),
    (11, "Modificar legítimamente 5 archivos comunes en 4 s", "MEDIO", [],
     lambda: en_tiempos([0, 1, 2, 3, 4], lambda i: editar_legitimo(COMUNES[i])), 4),
]
ORDEN = {"BAJO": 1, "MEDIO": 2, "ALTO": 3}


def ejecutar(n, accion, esperado, opciones, funcion, disparador):
    monitor("stop")
    monitor("reset")
    r = monitor("start", "--umbral", "5", "--ventana", "10", *opciones)   # 5/10 salvo que la prueba diga otra cosa
    if r.returncode != 0:
        return [n, accion, esperado, "ERROR al iniciar", "-", "NO"], r.stderr
    desde = LOG.stat().st_size                  # todo lo que se escriba a partir de acá es de esta prueba
    hora_accion = funcion()
    time.sleep(1.5)                             # margen para que lleguen los eventos
    activo = monitor("status").returncode == 0  # prueba 1: sigue en segundo plano
    monitor("stop")

    with open(LOG, encoding="utf-8") as f:
        f.seek(desde)
        fragmento = [l for l in f.read().splitlines() if " | INFO | " not in l]
    eventos = [l.split(" | ") for l in fragmento]
    niveles = [e[5] for e in eventos]
    obtenido = max(niveles, key=ORDEN.get) if niveles else "sin eventos"

    # Primera alerta (MEDIO o ALTO) y tiempo desde la acción que debía dispararla.
    alerta = next((e for e in eventos if e[5] in ("MEDIO", "ALTO")), None)
    demora, ok_disparador = "-", True
    if alerta:
        hora = datetime.strptime(alerta[0], "%Y-%m-%d %H:%M:%S.%f")
        ms = (hora - hora_accion).total_seconds() * 1000   # el log tiene resolución de 1 ms
        demora = "< 1 ms" if ms < 1 else f"{ms:.0f} ms"
        if isinstance(disparador, int):         # la alerta debe salir en el N-ésimo archivo, no antes
            ok_disparador = COMUNES[disparador] in alerta[2]
    detalle = f"{obtenido}, {len(eventos)} evento(s)"
    if n == 1:
        cambio = eventos and eventos[0][3] != eventos[0][4]
        detalle += f", proceso activo: {'sí' if activo else 'no'}, hash cambió: {'sí' if cambio else 'no'}"
        ok_disparador = activo and cambio
    paso = "SÍ" if obtenido == esperado and ok_disparador else "NO"
    return [n, accion, esperado, detalle, demora, paso], "\n".join(fragmento)


def main():
    if not COMUNES:
        monitor("reset")
        globals()["COMUNES"] = sorted(p.name for p in LAB.glob("[0-9][0-9]_*"))
    elegidas = {int(a) for a in sys.argv[1:]} or {p[0] for p in PRUEBAS}
    SALIDA.mkdir(exist_ok=True)
    filas = []
    for prueba in PRUEBAS:
        if prueba[0] not in elegidas:
            continue
        print(f"Prueba {prueba[0]:>2}: {prueba[1]} ...", end=" ", flush=True)
        fila, fragmento = ejecutar(*prueba)
        (SALIDA / f"prueba_{prueba[0]:02d}.log").write_text(fragmento + "\n", encoding="utf-8")
        print(f"{fila[3]} -> {'pasó' if fila[5] == 'SÍ' else 'FALLÓ'}")
        filas.append(fila)

    tabla = ["| N.º | Acción | Esperado | Obtenido | Tiempo hasta la alerta | ¿Pasó? |",
             "|---|---|---|---|---|---|"]
    tabla += ["| " + " | ".join(str(c) for c in f) + " |" for f in filas]
    (SALIDA / "tabla_pruebas.md").write_text("\n".join(tabla) + "\n", encoding="utf-8")
    print("\n" + "\n".join(tabla))
    monitor("reset")


if __name__ == "__main__":
    main()
