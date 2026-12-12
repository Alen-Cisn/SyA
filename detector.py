"""
detector.py — Lógica de detección (NO depende de watchdog).

Recibe eventos ya traducidos ("CREADO", "MODIFICADO", "ELIMINADO", "MOVIDO"),
verifica integridad con SHA-256, mantiene la ventana móvil y clasifica el
nivel de riesgo. Cada decisión se escribe en el log mediante la función
`registrar` que se recibe en el constructor.

Niveles (enunciado):
  BAJO  -> evento en archivo común que no alcanza el umbral.
  MEDIO -> la cantidad de archivos distintos modificados alcanza el umbral
           dentro de la ventana configurada.
  ALTO  -> modificación, eliminación o cambio de nombre del archivo señuelo.
Si coinciden varias condiciones se aplica la más alta.
"""
import hashlib
import time
from pathlib import Path

BAJO, MEDIO, ALTO = "BAJO", "MEDIO", "ALTO"
ORDEN = {"INFO": 0, BAJO: 1, MEDIO: 2, ALTO: 3}   # para elegir el nivel más alto

# Tipos de evento que suman a la ventana móvil. La creación no cuenta:
# un ransomware que escribe una copia cifrada y borra el original ya suma
# por la eliminación (si contara la creación, sumaría dos veces).
EVENTOS_QUE_CUENTAN = {"MODIFICADO", "ELIMINADO", "RENOMBRADO", "EXTENSION"}

# Temporales de editores y descargas: no son archivos del usuario.
SUFIJOS_TEMPORALES = ("~", ".swp", ".swx", ".tmp", ".part", ".crdownload")
# Archivos que crea el sistema operativo (Windows / macOS).
NOMBRES_SISTEMA = {"desktop.ini", "thumbs.db", ".ds_store"}

# Texto para el motivo del log según el tipo de evento.
DESCRIPCION = {"CREADO": "creado", "MODIFICADO": "modificado", "ELIMINADO": "eliminado",
               "RENOMBRADO": "renombrado", "EXTENSION": "con cambio de extensión"}


def sha256(ruta, bloque=65536):
    """Hash SHA-256 leyendo por bloques de 64 KiB (memoria constante)."""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(bloque), b""):
            h.update(trozo)
    return h.hexdigest()


def es_ignorado(ruta):
    """Ocultos (.algo), temporales (algo~, .swp, ~$doc.docx de Office), '4913' de vim
    y archivos del sistema (desktop.ini, Thumbs.db)."""
    nombre = Path(ruta).name
    return (nombre.startswith((".", "~")) or nombre.endswith(SUFIJOS_TEMPORALES)
            or nombre.isdigit() or nombre.lower() in NOMBRES_SISTEMA)


class Detector:
    def __init__(self, directorio, senuelo, umbral, ventana, registrar):
        self.dir = Path(directorio)
        self.senuelo = Path(senuelo)
        self.umbral = umbral            # cantidad mínima de archivos distintos
        self.ventana = ventana          # segundos de la ventana móvil
        self.registrar = registrar      # registrar(tipo, ruta, hash_ant, hash_act, nivel, motivo)
        self.hashes = {}                # {ruta: último hash conocido}  -> línea base
        self.recientes = {}             # {ruta: último timestamp}      -> ventana móvil

    # ------------------------------------------------------------------ base
    def linea_base(self):
        """Calcula y registra el hash inicial de cada archivo del directorio."""
        for ruta in sorted(self.dir.iterdir()):
            if ruta.is_file() and not es_ignorado(ruta):
                h = self._hash(ruta)
                if h:
                    self.hashes[ruta] = h
                    self.registrar("LINEA_BASE", ruta, "-", h, "INFO", "hash inicial")
        return len(self.hashes)

    def _hash(self, ruta):
        """Devuelve el hash o None si no se pudo leer (y registra el error)."""
        for intento in range(3):
            try:
                return sha256(ruta)
            except FileNotFoundError:
                return None          # ya no existe (temporal efímero): su eliminación se registra aparte
            except PermissionError as e:
                error = e            # Windows: quien escribe puede bloquearlo un instante -> reintentar
                time.sleep(0.1)
            except OSError as e:
                error = e
                break
        self.registrar("ERROR_LECTURA", ruta, "-", "-", BAJO, f"no se pudo leer: {error.strerror}")
        return None

    # --------------------------------------------------------------- eventos
    def evento(self, tipo, ruta, destino=None):
        """Procesa un evento. Devuelve (nivel, motivo) o None si se descartó."""
        ruta = Path(ruta)
        destino = Path(destino) if destino else None
        es_senuelo = self.senuelo in (ruta, destino)

        # 1) Normalizar lo que hacen los editores al guardar.
        if tipo == "MOVIDO":
            if es_ignorado(ruta):
                # Guardado atómico: el editor escribe ".tmp" y lo renombra sobre el original.
                tipo = "MODIFICADO" if destino in self.hashes else "CREADO"
                ruta, destino = destino, None
            elif es_ignorado(destino) and not es_senuelo:
                return None   # vim aparta el original como "archivo~": no es un renombre real
            else:
                tipo = "EXTENSION" if ruta.suffix != destino.suffix else "RENOMBRADO"
        if tipo == "CREADO" and ruta in self.hashes:
            tipo = "MODIFICADO"   # se recreó un archivo que ya conocíamos (borrar + escribir)
        if es_ignorado(ruta) and not es_senuelo:
            return None

        # 2) Integridad: comparar con el último hash y actualizar la referencia.
        anterior = self.hashes.get(ruta, "-")
        actual = "-"
        if tipo in ("CREADO", "MODIFICADO"):
            actual = self._hash(ruta)
            if actual is None and not es_senuelo:
                return None                      # error de lectura ya registrado
            if actual == anterior:
                return None                      # evento duplicado: el contenido no cambió
            self.hashes[ruta] = actual or "-"
        elif tipo == "ELIMINADO":
            self.hashes.pop(ruta, None)
        else:                                    # RENOMBRADO / EXTENSION: el contenido es el mismo
            actual = self.hashes.pop(ruta, None) or self._hash(destino) or "-"
            self.hashes[destino] = actual

        # 3) Ventana móvil {ruta: último_timestamp}: cada archivo cuenta una sola vez.
        ahora = time.monotonic()
        if tipo in EVENTOS_QUE_CUENTAN:
            if destino:                          # un renombre sigue siendo el mismo archivo
                self.recientes.pop(ruta, None)
            self.recientes[destino or ruta] = ahora
        self.recientes = {r: t for r, t in self.recientes.items() if ahora - t <= self.ventana}
        cantidad = len(self.recientes)

        # 4) Clasificación: se evalúan todas las condiciones y gana la más alta.
        condiciones = [(BAJO, f"archivo común {DESCRIPCION[tipo]} "
                              f"({cantidad}/{self.umbral} archivos en {self.ventana:g} s)")]
        if tipo in EVENTOS_QUE_CUENTAN and cantidad >= self.umbral:
            condiciones.append((MEDIO, f"ALERTA: {cantidad} archivos distintos modificados "
                                       f"en {self.ventana:g} s (umbral {self.umbral})"))
        if es_senuelo:
            condiciones.append((ALTO, f"ALERTA: archivo señuelo {DESCRIPCION[tipo]}"))
        nivel = max((n for n, _ in condiciones), key=ORDEN.get)
        motivo = "; ".join(m for n, m in condiciones if n != BAJO) or condiciones[0][1]

        texto_ruta = f"{ruta} -> {destino}" if destino else ruta
        self.registrar(tipo, texto_ruta, anterior, actual, nivel, motivo)
        return nivel, motivo
