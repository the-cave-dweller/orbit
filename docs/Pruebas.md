# Verificación de Orbit 0.2.0

## Servicio nativo

Se probaron dos identidades nuevas por TCP y TLS en la interfaz local. Las pruebas abarcan el código de vinculación, la caducidad de una solicitud, el rechazo de un certificado distinto, la reconexión con el certificado guardado y la desvinculación. También se verificó una transferencia de 196 609 bytes entre dos instancias de Orbit.

El proveedor LAN de KDE Connect 26.12.0 se ejecutó en un espacio de nombres de red privado, con una sesión D-Bus y una pantalla virtual. Orbit se conectó mediante su propio motor. Pasaron las pruebas de escritura, teclado, movimiento del puntero, texto compartido y transferencia de 65 536 bytes, además de las pruebas multimedia con dos reproductores y las de volumen con la salida nula de PipeWire. El receptor dejó de aceptar entradas al desvincularlo.

En FuriOS ARM64 con Phosh se importó un vínculo local existente y se retiró el paquete de KDE Connect del teléfono. Tras reiniciar el servicio de Orbit se recuperó la conexión con el receptor de escritorio y se leyeron sus funciones disponibles. Esta comprobación no envió pulsaciones al escritorio real.

## Pruebas del modo opcional por D-Bus

Se probó en CachyOS x86-64 con KDE Connect 26.12.0, PySide6 6.12.1, GTK 4.24.2 y libadwaita 1.10.0. `./iniciar --kdeconnect --status` pudo leer el servicio normal del escritorio. Este servicio no tenía otros dispositivos disponibles durante las pruebas. Los datos de las capturas de la aplicación se simularon con `--demo`.

## Resultados

| Prueba | Resultado |
| --- | --- |
| Protocolo y estados | Pasaron 10 pruebas de mapeo de teclas, perfiles, permisos por complemento, volumen, selección, vinculación, validación y tratamiento de enlaces y archivos. |
| Qt Quick y libadwaita | Pasaron las dos pruebas de interacción local. Incluyen cambio de equipo, gestos, escritura y prevención de envíos a otro equipo si cambia el destino con un diálogo abierto. |
| Integración con KDE Connect | Pasaron 12 comprobaciones de descubrimiento en bucle local, vínculo, perfil, escritura, flecha, borrado, seleccionar todo, movimiento relativo del puntero, texto compartido, archivo y desvinculación. El receptor dejó de aceptar entrada del cliente tras desvincular. |
| Multimedia | Pasaron 11 comprobaciones con dos reproductores MPRIS de prueba, incluidos metadatos, reproducción y pausa, selección, pista anterior y siguiente, desconexión y volumen de 45 a 50. |
| Volumen del sistema | Pasaron 8 comprobaciones con una salida virtual de PipeWire. La lectura independiente de pactl confirmó 100, 95 y 90 por ciento, silencio, reactivación y vuelta a 95 y 100. |
| Empaquetado | Se generaron el paquete Arch y el paquete Debian. El instalador de usuario se probó en un prefijo temporal con espacios. |

El bucle local emplea la clase `TestDaemon` del proyecto KDE Connect y su biblioteca instalada. Usa D-Bus, el núcleo de KDE Connect y sus complementos reales dentro de una sesión temporal sin transporte de red. Solo el dispositivo receptor, los reproductores y la salida física se sustituyen por elementos de laboratorio. Una ventana Qt recibió el texto y la edición. El cursor de Xvfb se desplazó 18 píxeles a la derecha y 7 hacia arriba. Se comparó byte por byte un archivo de 65 536 bytes cuyo nombre incluía espacios, una almohadilla y un carácter acentuado.

Las pruebas no miden alcance Wi-Fi, permisos de un compositor Wayland real, recepción física de Android, latencia de red ni compatibilidad de un modelo concreto de teléfono Linux. El soporte de batería y de llamadas de localización se verificó en el código o con datos de prueba, sin hacer sonar un teléfono. El flujo de [paquetes de Linux](https://github.com/the-cave-dweller/orbit/actions/workflows/packages.yml) instala cada variante en su distribución y ejecuta las pruebas del núcleo y del mando desde el paquete instalado. Las pruebas en ARM64 usan ejecutores nativos.

## Cómo repetirlas

En la raíz de las fuentes, con las dependencias de ambas interfaces, QtTest y Xvfb instalados, usa los siguientes comandos.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B tests/qt_smoke.py
xvfb-run -a python3 -B tests/gtk_smoke.py
```

Para las pruebas de integración necesitas los encabezados de la **misma versión** que la biblioteca instalada. El arnés está preparado para el sistema Arch utilizado, con Qt 6, KDE Frameworks 6, libkdeconnectcore.so.26, pkg-config, g++, D-Bus, Xvfb, xauth, xdotool, PipeWire con el módulo Pulse y pactl.

```sh
git clone --depth 1 --branch v26.12.0 https://github.com/KDE/kdeconnect-kde.git /tmp/orbit-kde-src
./tests/loopback.sh /tmp/orbit-kde-src
./tests/volume.sh /tmp/orbit-kde-src
```

Cada script anterior crea su propia pantalla virtual y directorio de usuario, separa los buses de sesión y usa solo el proveedor de bucle local. Los scripts en Python comprueban ese aislamiento. El segundo arnés inicia una instancia temporal de PipeWire con una única salida nula. No necesita reproducir audio.

Para probar el motor propio contra el proveedor LAN real se necesita también Bubblewrap con espacios de nombres de red disponibles. Los comandos siguientes limitan la red al bucle local y usan identidades temporales.

```sh
./tests/native_lan.sh /tmp/orbit-kde-src
./tests/native_lan.sh /tmp/orbit-kde-src volume
```

## Prueba física sugerida

1. En el segundo equipo abre KDE Connect y confirma los códigos de vinculación en la red local.
2. Envía un ping y un archivo pequeño. Comprueba el archivo en Descargas.
3. En el destino abre un editor vacío. Desde Orbit escribe una palabra, mueve el cursor y prueba las flechas. Verifica Atrás e Inicio según el perfil del destino.
4. Abre una sesión multimedia en el destino. Prueba pausa, pista siguiente y el nivel de volumen. Ten en cuenta que algunos reproductores no publican todas las acciones.
5. En Android comprueba los permisos descritos en [Android.md](Android.md). En Wayland revisa la autorización que muestre el escritorio.
