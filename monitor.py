#!/usr/bin/env python3
"""
monitor.py — Detección temprana de ransomware basada en comportamiento.

Uso:
  python monitor.py reset                 restablece el directorio de laboratorio
  python monitor.py start [opciones]      inicia el monitor en segundo plano
  python monitor.py status                muestra si está activo y con qué configuración
  python monitor.py watch                 muestra eventos y alertas en tiempo real
  python monitor.py stop                  detiene el monitor
  python monitor.py run [opciones]        ejecuta en primer plano (lo usa start y systemd)

Opciones (sobrescriben config.json): --dir --senuelo --umbral --ventana --log --config

Funciona en Linux y en Windows 11. Las diferencias entre sistemas están
concentradas en pid_es_monitor() y en cmd_start().
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from detector import Detector

BASE = Path(__file__).resolve().parent
ESTADO = BASE / "estado.json"        # PID y configuración del monitor en ejecución
ERRORES = BASE / "logs" / "monitor.err"       # salida de errores del proceso en segundo plano
DETENER = BASE / "detener.pedido"    # "stop" crea este archivo; el monitor lo ve y cierra limpio
WINDOWS = os.name == "nt"
DEFECTO = {"directorio": "laboratorio", "senuelo": "000_confidencial.txt",
           "umbral": 5, "ventana": 10, "log": "logs/log.txt"}


# ============================================================ configuración
def cargar_config(args):
    """Valores por defecto < config.json < argumentos de la línea de comandos."""
    cfg = dict(DEFECTO)
    archivo = Path(args.config or BASE / "config.json")
    if archivo.exists():
        cfg.update(json.loads(archivo.read_text(encoding="utf-8")))
    for clave, valor in [("directorio", args.dir), ("senuelo", args.senuelo), ("umbral", args.umbral),
                         ("ventana", args.ventana), ("log", args.log)]:
        if valor is not None:
            cfg[clave] = valor

    # Rutas relativas: directorio y log respecto del proyecto; señuelo respecto del directorio.
    cfg["directorio"] = (BASE / cfg["directorio"]).resolve()
    cfg["senuelo"] = (cfg["directorio"] / cfg["senuelo"]).resolve()
    cfg["log"] = (BASE / cfg["log"]).resolve()

    # Validaciones
    if int(cfg["umbral"]) < 1:
        sys.exit("Error: el umbral debe ser al menos 1.")
    if float(cfg["ventana"]) <= 0:
        sys.exit("Error: la ventana debe ser mayor que 0 segundos.")
    if cfg["log"].is_relative_to(cfg["directorio"]):
        sys.exit("Error: log.txt debe estar FUERA del directorio monitoreado "
                 "(si no, cada línea del log generaría un nuevo evento).")
    if cfg["senuelo"].parent != cfg["directorio"]:
        sys.exit("Error: el señuelo debe estar dentro del directorio monitoreado.")
    cfg["umbral"], cfg["ventana"] = int(cfg["umbral"]), float(cfg["ventana"])
    cfg["log"].parent.mkdir(parents=True, exist_ok=True)
    return cfg


# ===================================================================== log
def escribir_log(archivo, tipo, ruta, hash_ant, hash_act, nivel, motivo):
    """Una línea por evento: fecha | tipo | ruta | hash anterior | hash actual | nivel | motivo"""
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    linea = " | ".join(str(c) for c in (fecha, tipo, ruta, hash_ant, hash_act, nivel, motivo))
    with open(archivo, "a", encoding="utf-8") as f:   # abrir y cerrar: cada línea queda en disco
        f.write(linea + "\n")


# ======================================================= proceso residente
def run(cfg):
    """Bucle principal del monitor (primer plano)."""
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer

    log = lambda *campos: escribir_log(cfg["log"], *campos)
    det = Detector(cfg["directorio"], cfg["senuelo"], cfg["umbral"], cfg["ventana"], log)

    class Manejador(FileSystemEventHandler):
        # watchdog -> tipos del detector. "closed" = se cerró un archivo escrito (solo Linux).
        TIPOS = {"created": "CREADO", "modified": "MODIFICADO", "closed": "MODIFICADO",
                 "deleted": "ELIMINADO", "moved": "MOVIDO"}

        def on_any_event(self, evento):
            tipo = self.TIPOS.get(evento.event_type)
            if tipo and not evento.is_directory:
                det.evento(tipo, evento.src_path, evento.dest_path or None)

    log("INICIO", cfg["directorio"], "-", "-", "INFO",
        f"pid={os.getpid()} umbral={cfg['umbral']} ventana={cfg['ventana']:g}s "
        f"senuelo={cfg['senuelo'].name}")
    cantidad = det.linea_base()          # primero la línea base, después escuchar eventos

    observador = Observer()
    observador.schedule(Manejador(), str(cfg["directorio"]), recursive=False)
    observador.start()

    DETENER.unlink(missing_ok=True)      # descartar un pedido de detención viejo
    estado = {"pid": os.getpid(), "inicio": datetime.now().isoformat(timespec="seconds"),
              "archivos": cantidad, **{k: str(v) for k, v in cfg.items()}}
    ESTADO.write_text(json.dumps(estado, indent=2, ensure_ascii=False))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # systemctl stop / kill -> salida limpia

    try:
        while observador.is_alive() and not DETENER.exists():
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        observador.stop()
        observador.join()
        log("DETENIDO", cfg["directorio"], "-", "-", "INFO", "monitor detenido")
        ESTADO.unlink(missing_ok=True)
        DETENER.unlink(missing_ok=True)


def pid_es_monitor(pid):
    """¿El PID existe y es nuestro monitor? Se consulta distinto en cada sistema."""
    if WINDOWS:
        # OJO: en Windows os.kill(pid, 0) NO consulta, MATA el proceso. Se usa tasklist.
        salida = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                capture_output=True, text=True).stdout.lower()
        return f'"{pid}"' in salida and "python" in salida
    try:
        os.kill(pid, 0)                  # Linux: señal 0 solo pregunta si el proceso existe
        return b"monitor.py" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return False


def proceso_activo():
    """Devuelve el estado guardado si el monitor está corriendo; si no, None."""
    if not ESTADO.exists():
        return None
    estado = json.loads(ESTADO.read_text())
    if pid_es_monitor(estado["pid"]):
        return estado
    ESTADO.unlink(missing_ok=True)       # PID viejo (el monitor murió sin limpiar)
    return None


# ============================================================ subcomandos
def cmd_start(args):
    if (e := proceso_activo()):
        sys.exit(f"El monitor ya está en ejecución (PID {e['pid']}).")
    cfg = cargar_config(args)                     # valida antes de lanzar
    comando = [sys.executable, str(BASE / "monitor.py"), "run"]
    for opcion in ("config", "dir", "senuelo", "umbral", "ventana", "log"):
        if getattr(args, opcion) is not None:
            comando += [f"--{opcion}", str(getattr(args, opcion))]
    # Desligar el proceso de la terminal para que siga vivo al cerrarla.
    if WINDOWS:   # sin consola propia y en otro grupo (Ctrl+C en la terminal no le llega)
        desligar = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
    else:         # nueva sesión (setsid): no recibe el cierre de la terminal
        desligar = {"start_new_session": True}
    ERRORES.parent.mkdir(parents=True, exist_ok=True)
    with open(ERRORES, "a") as err:
        hijo = subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=err, **desligar)
    # Esperar hasta 5 s a que el monitor termine la línea base y escriba estado.json.
    # (No se compara con hijo.pid: en Windows el python.exe de un venv es un lanzador
    #  que crea otro proceso, así que el PID real es el que el monitor guarda.)
    for _ in range(50):
        if (e := proceso_activo()):
            print(f"Monitor iniciado (PID {e['pid']}) sobre {cfg['directorio']}")
            print(f"  {e['archivos']} archivos en la línea base | umbral {cfg['umbral']} "
                  f"archivos en {cfg['ventana']:g} s | log: {cfg['log']}")
            return
        if hijo.poll() is not None:
            break
        time.sleep(0.1)
    sys.exit(f"No se pudo iniciar el monitor. Ver {ERRORES}")


def cmd_stop(args):
    e = proceso_activo()
    if not e:
        sys.exit("El monitor no está en ejecución.")
    # Pedido de detención por archivo: funciona igual en Linux y en Windows
    # (en Windows no hay SIGTERM real: os.kill termina el proceso sin dejarlo cerrar el log).
    DETENER.touch()
    for _ in range(50):
        if not ESTADO.exists():
            print(f"Monitor detenido (PID {e['pid']}).")
            return
        time.sleep(0.1)
    os.kill(e["pid"], signal.SIGTERM)    # último recurso: no respondió en 5 s
    ESTADO.unlink(missing_ok=True)
    DETENER.unlink(missing_ok=True)
    sys.exit(f"El monitor no respondió; se forzó su cierre (PID {e['pid']}).")


def cmd_status(args):
    e = proceso_activo()
    if not e:
        print("Estado: DETENIDO")
        sys.exit(3)                               # mismo código que usa systemctl
    print(f"Estado: ACTIVO (PID {e['pid']}, desde {e['inicio']})")
    for clave in ("directorio", "senuelo", "umbral", "ventana", "log", "archivos"):
        print(f"  {clave:<11}{e[clave]}")


COLORES = {"ALTO": "\033[1;31m", "MEDIO": "\033[1;33m", "BAJO": "\033[32m", "INFO": "\033[36m"}


def cmd_watch(args):
    """Muestra el log en tiempo real (como tail -f) con colores por nivel."""
    archivo = cargar_config(args)["log"]
    usar_color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    if WINDOWS and usar_color:
        os.system("")                    # truco conocido: activa los colores ANSI en la consola de Windows
    print(f"Mostrando {archivo} (Ctrl+C para salir)\n")
    archivo.touch()
    with open(archivo, encoding="utf-8") as f:
        lineas = f.readlines()
        for linea in lineas[-args.lineas:]:
            mostrar(linea, usar_color)
        try:
            while True:
                linea = f.readline()
                if linea:
                    mostrar(linea, usar_color)
                else:
                    if f.tell() > archivo.stat().st_size:   # el log se vació: volver al inicio
                        f.seek(0)
                    time.sleep(0.2)
        except KeyboardInterrupt:
            print()


def mostrar(linea, usar_color):
    campos = linea.rstrip("\n").split(" | ")
    if len(campos) != 7:
        return print(linea, end="")
    fecha, tipo, ruta, ant, act, nivel, motivo = campos
    hashes = f"  {ant[:8]}->{act[:8]}" if act != "-" and tipo != "LINEA_BASE" else ""
    texto = f"{fecha[11:]}  {nivel:<5}  {tipo:<12} {Path(ruta.split(' -> ')[0]).name}" \
            + (f" -> {Path(ruta.split(' -> ')[1]).name}" if " -> " in ruta else "") \
            + f"{hashes}  {motivo}"
    color = COLORES.get(nivel, "\033[35m")            # ERROR u otros: magenta
    print(f"{color}{texto}\033[0m" if usar_color else texto)


def cmd_reset(args):
    from laboratorio import restablecer
    if proceso_activo():
        sys.exit("Detené el monitor antes de restablecer (si no, se generarían alertas).")
    cfg = cargar_config(args)
    n = restablecer(cfg["directorio"], cfg["senuelo"])
    print(f"Laboratorio restablecido: {n} archivos en {cfg['directorio']}")


def main():
    p = argparse.ArgumentParser(description="Monitor de detección temprana de ransomware")
    sub = p.add_subparsers(dest="comando", required=True)
    for nombre in ("start", "stop", "status", "watch", "reset", "run"):
        s = sub.add_parser(nombre)
        s.add_argument("--config", help="archivo de configuración (por defecto config.json)")
        s.add_argument("--dir", help="directorio a monitorear")
        s.add_argument("--senuelo", help="nombre del archivo señuelo dentro del directorio")
        s.add_argument("--umbral", type=int, help="archivos distintos para alerta MEDIO")
        s.add_argument("--ventana", type=float, help="segundos de la ventana móvil")
        s.add_argument("--log", help="ruta del log (fuera del directorio)")
        if nombre == "watch":
            s.add_argument("--lineas", type=int, default=20, help="líneas previas a mostrar")
    args = p.parse_args()
    if args.comando == "run":
        run(cargar_config(args))
    else:
        globals()[f"cmd_{args.comando}"](args)


if __name__ == "__main__":
    main()
