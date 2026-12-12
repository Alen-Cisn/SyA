# Detección temprana de ransomware basada en comportamiento

TP final de Seguridad y Auditoría (UNO, 2026). Autor: Cisneros Ian.
Sistemas operativos: Linux (desarrollado y probado en Arch Linux) y Windows 11.

## Instalación

Linux (Arch):

    sudo pacman -S python-watchdog          # opción A: paquete del sistema
    python -m venv .venv && .venv/bin/pip install -r requirements.txt   # opción B: entorno virtual

Windows 11 (PowerShell o Windows Terminal, con Python 3 de python.org):

    py -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    .venv\Scripts\python monitor.py reset

En Windows los comandos son los mismos, usando `.venv\Scripts\python` en lugar de `python`.

## Uso
    python monitor.py reset      # crea/restablece laboratorio/ (12 archivos + señuelo)
    python monitor.py start      # inicia en segundo plano
    python monitor.py status     # estado y configuración activa
    python monitor.py watch      # eventos y alertas en tiempo real (otra terminal)
    python monitor.py stop       # detiene
    python pruebas.py            # reproduce las 11 pruebas -> resultados/

Configuración en `config.json`; cualquier valor se puede sobrescribir:
`python monitor.py start --umbral 3 --ventana 5`.

## Archivos
| Archivo | Contenido |
|---|---|
| `detector.py` | Lógica: SHA-256, ventana móvil, niveles (no depende de watchdog) |
| `monitor.py` | CLI, proceso residente, integración con watchdog, log |
| `laboratorio.py` | Archivos ficticios y señuelo |
| `pruebas.py` | Pruebas automáticas del enunciado |
| `systemd/sya-monitor.service` | Linux, opcional: servicio de usuario de systemd |
| `windows/inicio_automatico.cmd` | Windows, opcional: inicio automático al iniciar sesión |
| `logs/` | Registros de auditoría y errores del monitor. Se crea automáticamente. |

## Diferencias entre sistemas (todas en `monitor.py`)
| Aspecto | Linux | Windows 11 |
|---|---|---|
| Eventos del sistema de archivos | inotify | ReadDirectoryChangesW |
| ¿El PID sigue vivo? | `os.kill(pid, 0)` + `/proc/<pid>/cmdline` | `tasklist` (en Windows `os.kill` mata el proceso) |
| Desligar de la terminal | `start_new_session` (setsid) | `DETACHED_PROCESS` + `CREATE_NEW_PROCESS_GROUP` |
| Detener | archivo `detener.pedido` (igual en ambos) | ídem |
| Inicio automático (opcional) | systemd `--user` | carpeta Inicio del usuario |
