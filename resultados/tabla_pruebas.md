| N.º | Acción | Esperado | Obtenido | Tiempo hasta la alerta | ¿Pasó? |
|---|---|---|---|---|---|
| 1 | Iniciar en segundo plano y modificar un archivo común | BAJO | BAJO, 1 evento(s), proceso activo: sí, hash cambió: sí | - | SÍ |
| 2 | Modificar un mismo archivo 6 veces en 5 s | BAJO | BAJO, 3 evento(s) | - | SÍ |
| 3 | Modificar 5 archivos distintos en 4 s | MEDIO | MEDIO, 5 evento(s) | 1009 ms | SÍ |
| 4 | Modificar 5 archivos distintos con 11 s entre cada uno | BAJO | BAJO, 5 evento(s) | - | SÍ |
| 5 | Umbral = 1; modificar un archivo común | MEDIO | MEDIO, 1 evento(s) | 1018 ms | SÍ |
| 6 | Umbral 3 / ventana 5 s; 3 archivos en 4 s (s 0, 2, 4) | MEDIO | MEDIO, 3 evento(s) | 1009 ms | SÍ |
| 7 | Umbral 3 / ventana 5 s; 3 archivos en s 0, 3 y 7 | BAJO | BAJO, 3 evento(s) | - | SÍ |
| 8 | Modificar el contenido del señuelo | ALTO | ALTO, 1 evento(s) | 1013 ms | SÍ |
| 9 | Cambiar el nombre del señuelo | ALTO | ALTO, 1 evento(s) | 1043 ms | SÍ |
| 10 | Eliminar el señuelo | ALTO | ALTO, 1 evento(s) | 1007 ms | SÍ |
| 11 | Modificar legítimamente 5 archivos comunes en 4 s | MEDIO | MEDIO, 5 evento(s) | 8 ms | SÍ |
