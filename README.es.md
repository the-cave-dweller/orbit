<p align="center"><img src="orbit/orbit.svg" width="84" alt=""></p>

# Orbit

[![Linux packages](https://github.com/the-cave-dweller/orbit/actions/workflows/packages.yml/badge.svg?branch=main)](https://github.com/the-cave-dweller/orbit/actions/workflows/packages.yml)

[English](README.md) · **Español** · **[Descargar la última versión](https://github.com/the-cave-dweller/orbit/releases/latest)**

**Orbit es un cliente de KDE Connect para teléfonos y escritorios Linux.** Convierte tu teléfono en un mando para el equipo de la sala o usa tu computadora para enviar archivos, escribir en otro dispositivo y controlar la reproducción.

Elige entre dos interfaces táctiles en español. Qt 6 Quick se integra con Plasma y Plasma Mobile. GTK 4 con libadwaita se adapta a GNOME y Phosh.

**Orbit funciona por sí solo.** Detecta equipos por IPv4 en la red local y se comunica con el protocolo 8 de KDE Connect mediante TLS. En la computadora o el Android que quieras controlar puedes seguir usando KDE Connect.

| Qt Quick | GTK 4 y libadwaita |
| --- | --- |
| ![Mando Qt](docs/qt-mando-860.png) | ![Mando libadwaita](docs/gtk-mando-860.png) |
| ![Equipo Qt](docs/qt-equipo-860.png) | ![Equipo libadwaita](docs/gtk-equipo-860.png) |

Estas capturas usan el modo de prueba y datos ficticios.

## Empezar

Una vez instaladas las [dependencias](#instalación-opcional), puedes ejecutar Orbit desde las fuentes.

```sh
git clone https://github.com/the-cave-dweller/orbit.git
cd orbit
./iniciar
```

Si descargaste el ZIP de GitHub, abre la carpeta descomprimida y ejecuta `./iniciar`. Si tu gestor de archivos omitió el permiso de ejecución, usa `sh iniciar`. En Plasma se elige Qt. En GNOME y Phosh se prefiere libadwaita. Puedes elegir con `./iniciar --qt` o `./iniciar --gtk`.

1. Abre KDE Connect en el otro equipo. Pon ambos en la misma red local.
2. En **Equipo**, pulsa buscar y elige el dispositivo. Si ya está vinculado, podrás usar sus funciones disponibles. Si es nuevo, pulsa **Vincular equipo** y compara el código de ambas pantallas antes de aceptar.
3. Para comprobar la conexión, envía un ping. Para compartir, selecciona un archivo o escribe un enlace o texto. **Enviar portapapeles** comparte el texto actual solo al pulsar el botón. Orbit recibe archivos en la carpeta **Orbit** de Descargas y muestra las notificaciones que comparta el otro equipo. No abre enlaces ni archivos automáticamente.
4. Abre **Mando**. Desliza un dedo en el panel para mover el puntero, toca para hacer clic y utiliza la franja derecha para desplazarte. Mantén pulsadas las flechas para repetir. El texto se escribe en el campo activo del otro equipo. Los atajos Ctrl+A, Ctrl+C y Ctrl+V actúan allí.
5. Para controlar la música, abre una sesión multimedia en el destino. Elige el reproductor en la tarjeta de sonido cuando haya varios. Orbit prefiere el volumen de la salida de sistema anunciada como predeterminada. Si el destino solo ofrece volumen de reproducción, controla esa sesión. El silencio requiere una salida del sistema.

### Ajustar el mando

**Auto** toma como referencia el tipo que declara el destino. Usa el perfil Android para teléfonos, tabletas y televisores. En los demás equipos envía teclas de escritorio. Si el destino es un teléfono con Linux o un televisor con Plasma Bigscreen, selecciona **Linux** en Navegación. El perfil se recuerda por equipo en `$XDG_CONFIG_HOME/orbit/profiles.json` o `~/.config/orbit/profiles.json`. Seleccionar Auto borra esa preferencia.

| Control | Linux | Android |
| --- | --- | --- |
| Volver | Escape | Atrás |
| Inicio | Tecla Inicio | Pantalla de inicio |
| Doble clic o Recientes | Doble clic | Aplicaciones recientes |
| Teclado físico del equipo que ejecuta Orbit | En Qt, las flechas, Intro, Escape y Espacio actúan en Mando fuera de editores y selectores. En GTK, pulsa primero el icono de teclado en Navegación. | Mismo comportamiento del emisor. El receptor necesita tener permiso y foco. |

Los botones se habilitan según los complementos que KDE Connect tenga cargados. Android puede anunciar el complemento aunque falte autorizar Accesibilidad o seleccionar el método de entrada. Prueba Tab o toca primero un campo. En Wayland puede aparecer una petición del portal de escritorio. Revisa los permisos en [la guía de Android y el análisis de los dos APK](docs/Android.md). El mando envía acciones a un dispositivo vinculado. La pantalla permanece en el equipo de destino.

Si no aparece el otro equipo, comprueba que la red permita tráfico entre clientes y pulsa buscar. `./iniciar --status` muestra los equipos disponibles y las funciones que anuncian.

### Servicio y vínculos

Al abrir una ventana, Orbit inicia su propio proceso de red. Sigue activo al cerrar la ventana para poder recibir archivos y avisos. Cierra todas las ventanas y ejecuta `./iniciar --stop-service` para detenerlo. Con `./iniciar --service` puedes iniciarlo sin abrir una ventana.

Para conservar los vínculos existentes en Linux, detén el servicio local de KDE Connect y desactiva su inicio automático. Antes del primer arranque normal ejecuta una sola vez `./iniciar --import-kdeconnect`. Orbit copia la identidad y los certificados de confianza dentro del mismo equipo. Mantén las dos copias privadas y usa solo un servicio con esa identidad. Después de la importación cada servicio mantiene su propia lista de vínculos.

Si prefieres usar el cliente anterior por D-Bus, detén el servicio de Orbit y abre `./iniciar --kdeconnect`. Ese modo requiere tener KDE Connect instalado. Orbit actúa como mando de un receptor compatible. No ejecuta comandos ni inyecta pulsaciones entrantes.

### Accesos directos

```sh
./iniciar --qt --mando
./iniciar --gtk --mando
./iniciar --demo --mando
./iniciar --perfil linux
./iniciar --status
```

En modo de prueba Orbit simula tres equipos sin usar la red.

## Instalación opcional

Descarga desde [GitHub Releases](https://github.com/the-cave-dweller/orbit/releases/latest) el paquete de tu sistema y arquitectura. En un FuriPhone con Phosh elige **Debian arm64 con libadwaita**. Si descargas también `SHA256SUMS`, comprueba los archivos con `sha256sum -c --ignore-missing SHA256SUMS`. Elige **un** paquete. `orbit-link-qt` usa Qt Quick y `orbit-link-gtk` usa GTK 4 con libadwaita. Ambos instalan el comando `orbit-link` y la misma entrada en el menú.

| Sistema | Arquitecturas | Instalar Qt desde la carpeta de descarga |
| --- | --- | --- |
| Debian 13 | amd64, arm64 | `sudo apt install ./orbit-link-qt_*.deb` |
| Fedora 45 | x86_64, aarch64 | `sudo dnf install --allowerasing ./orbit-link-qt-*.rpm` |
| Arch Linux / CachyOS | x86_64 | `sudo pacman -U ./orbit-link-qt-*.pkg.tar.zst` |
| Alpine 3.25 / postmarketOS | x86_64, aarch64 | `apk` ↓ |

Para libadwaita, cambia `-qt` por `-gtk`. Si usas postmarketOS, comprueba que su base sea compatible con Alpine 3.25. Los archivos APK de esta tabla son paquetes de Alpine Linux. Descarga la clave pública temporal de la misma arquitectura que tu APK. Guarda ambos archivos en una carpeta vacía y ejecuta los siguientes comandos para instalar el paquete sin guardar la clave en el sistema.

```sh
keys=$(mktemp -d)
cp /etc/apk/keys/*.pub ./*.rsa.pub "$keys/"
sudo apk --keys-dir "$keys" add ./orbit-link-qt-*.apk
rm -r "$keys"
```

GitHub Actions compila las dos interfaces en cada cambio. Cuando `main` incorpora una versión nueva en [`orbit/__init__.py`](orbit/__init__.py), las siete compilaciones deben pasar sus pruebas antes de que se publiquen los 14 paquetes en Releases. Las versiones ya publicadas conservan sus archivos originales. Para compilar en local usa `./packaging/build.sh arch` o `./packaging/build.sh deb`. Los paquetes se guardan en `dist/`.

Para usar la carpeta de fuentes basta con Python 3.10 o posterior, PyGObject con Gio, glib-networking, OpenSSL y una de las dos interfaces. Para Qt se requiere PySide6 6.8 o posterior, QtSvg, QtQuick, Controls, Dialogs, Templates, Window, Layouts y QtQml.WorkerScript. Para GTK se requiere GTK 4.12 o posterior, libadwaita 1.5 o posterior y sus módulos de introspección. En Arch y CachyOS puedes obtener todas las dependencias con `sudo pacman -S --needed glib-networking openssl python-gobject libadwaita gtk4 pyside6 qt6-declarative qt6-svg adwaita-icon-theme`. Consulta [el control de Debian](packaging/control) para la lista de paquetes en Debian 13.

Si usas las fuentes con las dependencias ya instaladas, `sh instalar.sh` instala una copia para tu usuario bajo `~/.local`. No es necesario hacerlo si utilizas el paquete del sistema. La instalación deja intacta la configuración de KDE Connect.

## Desarrollo

El modelo de [BesselDSP](https://github.com/the-cave-dweller/bessel-dsp) inspira la separación entre lógica común y dos interfaces nativas. La navegación por dispositivo y las acciones de compartir toman como referencia KDE Connect Android. La cruceta, el panel táctil, la repetición y los atajos se inspiran en [KDE TV Remote](https://github.com/Isksks/KDE-tv-remote).

- `orbit/service.py` y `orbit/hub.py` gestionan las sesiones, los vínculos y el estado de cada interfaz. `orbit/wire.py` establece las conexiones. `orbit/plugins.py` y `orbit/transfers.py` implementan los mensajes y las transferencias.
- `orbit/backend.py` mantiene el modo opcional por D-Bus con [KDE Connect para Linux](https://github.com/KDE/kdeconnect-kde/tree/v26.12.0).
- `orbit/client.py` procesa las llamadas fuera del hilo gráfico, escucha señales, combina movimientos pendientes y asocia cada acción al destino que vio el usuario. Descarta entradas antiguas.
- `orbit/protocol.py` traduce los controles. Solo el selector de archivo genera rutas locales de transferencia. Un texto escrito con el esquema file se comparte como texto.
- `orbit/Orbit.qml` y `orbit/qt.py` forman la interfaz Qt Quick. `orbit/gtk.py` y `orbit/gtk.css` forman la interfaz libadwaita.
- `packaging/build.sh deb` y `packaging/build.sh arch` producen los paquetes en `dist`. Se requieren dpkg-deb o makepkg con las dependencias correspondientes.
- [Pruebas, resultados y limitaciones](docs/Pruebas.md). Las pruebas de recepción se ejecutan en una sesión temporal aislada. No se validó el control de un teléfono físico.

Orbit es un cliente independiente compatible con KDE Connect. Su código se distribuye bajo [GPL-3.0-only](LICENSE). El paquete no incorpora los APK, el código de BesselDSP ni el servicio de KDE Connect.
