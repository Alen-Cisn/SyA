"""
laboratorio.py — Crea/restablece el directorio de prueba.

12 archivos de uso común con contenido FICTICIO + 1 archivo señuelo.
El señuelo empieza con "000_" para quedar primero en orden alfabético:
muchos ransomware recorren los directorios en ese orden, así que lo tocan
antes que a los archivos reales.
"""
from pathlib import Path

MARCA = ".laboratorio"   # archivo oculto que indica "este directorio se puede borrar"

ARCHIVOS = {
    "01_informe_ventas_2026.txt": "Informe de ventas 2026 (ficticio)\nEnero: 120 unidades\nFebrero: 98 unidades\n",
    "02_clientes.csv": "id,nombre,ciudad\n1,Ana Pérez,Morón\n2,Juan Gómez,Merlo\n3,Laura Díaz,Ituzaingó\n",
    "03_inventario.csv": "codigo,producto,stock\nA01,Teclado,15\nA02,Mouse,40\nA03,Monitor,7\n",
    "04_acta_reunion.md": "# Acta de reunión\n- Fecha: 10/03/2026\n- Temas: presupuesto, capacitación\n",
    "05_presupuesto.csv": "rubro,monto\nHardware,250000\nLicencias,80000\nCapacitación,45000\n",
    "06_contactos.json": '{"contactos": [{"nombre": "Soporte", "interno": 101}, {"nombre": "RRHH", "interno": 205}]}\n',
    "07_notas_proyecto.txt": "Notas del proyecto\n- Revisar backups semanales\n- Actualizar antivirus\n",
    "08_configuracion.ini": "[general]\nidioma=es\ntema=claro\n[red]\nproxy=no\n",
    "09_pagina_web.html": "<html><body><h1>Intranet (ficticia)</h1><p>Bienvenidos</p></body></html>\n",
    "10_consulta.sql": "SELECT nombre, ciudad FROM clientes WHERE ciudad = 'Morón';\n",
    "11_script_backup.py": "# Script de backup ficticio\nprint('copiando archivos...')\n",
    "12_facturas.xml": "<facturas><factura nro='0001' total='15000'/><factura nro='0002' total='8200'/></facturas>\n",
}

CONTENIDO_SENUELO = (
    "ARCHIVO SEÑUELO (canary file) — NO MODIFICAR\n"
    "Usuario: admin_ficticio\nClave: esto-no-es-una-clave-real\n"
)


def restablecer(directorio, senuelo):
    """Borra el contenido del laboratorio y vuelve a crear los archivos originales."""
    directorio, senuelo = Path(directorio), Path(senuelo)
    directorio.mkdir(parents=True, exist_ok=True)
    contenido = [p for p in directorio.iterdir()]
    # Seguridad: nunca vaciar un directorio que no fue creado por este script.
    if contenido and not (directorio / MARCA).exists():
        raise SystemExit(f"Error: {directorio} no está vacío y no es un laboratorio "
                         f"(falta {MARCA}). No se borra nada.")
    for p in contenido:
        if p.is_file() or p.is_symlink():
            p.unlink()
    (directorio / MARCA).write_text("directorio de laboratorio del TP\n")
    for nombre, texto in ARCHIVOS.items():
        (directorio / nombre).write_text(texto, encoding="utf-8")
    senuelo.write_text(CONTENIDO_SENUELO, encoding="utf-8")
    return len(ARCHIVOS) + 1
