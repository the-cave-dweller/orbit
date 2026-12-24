# Cómo usar el mando con Android

Orbit se comunica con el servicio local de KDE Connect por D-Bus. El servicio conserva los emparejamientos y transporta las acciones al dispositivo elegido. El teléfono puede usar la aplicación normal de KDE Connect. El APK de KDE TV Remote se estudió como referencia de diseño. No hace falta instalarlo.

## Si el destino es un teléfono o una tableta

1. Abre KDE Connect en Android y comprueba que los dos equipos se vean en la red local. Solicita el vínculo y compara el código en ambas pantallas antes de aceptar. Si no coincide, rechaza la solicitud.
2. En los ajustes de complementos del dispositivo, activa solo lo que necesites. En la versión analizada se usan estos nombres en español. Pueden cambiar según la traducción.
3. Para la primera prueba, abre una nota vacía, toca el campo de texto y prueba una palabra corta. Comprueba los clics y las flechas por separado. Que el dispositivo aparezca conectado no significa que Android haya habilitado todos los permisos.

| Función | Complemento en Android | Qué esperar |
| --- | --- | --- |
| Puntero y clics | Recibir movimiento del ratón | Requiere el servicio de accesibilidad de KDE Connect y Android 7 o posterior. Los gestos de arrastre continuos dependen de Android 8 o posterior. |
| Teclado por accesibilidad | Receptor de teclado vía accesibilidad | Requiere Android 8 o posterior. El destino necesita tener el foco. Si lo pierde, prueba Tab o toca el campo. Desde Android 13, el complemento usa acciones direccionales del sistema. En versiones anteriores puede limitarse a mover el cursor de texto. |
| Teclado como método de entrada | Receptor de teclado vía teclado de Android | Habilita el teclado de KDE Connect y selecciónalo en un editor. De forma predeterminada solo procesa pulsaciones con el teclado visible. Si está visible, tiene prioridad sobre el receptor de accesibilidad. |
| Multimedia | Control del reproductor de medios | Requiere acceso a las notificaciones y una sesión multimedia activa. El reproductor decide qué órdenes acepta. El volumen de la sesión se expresa de 0 a 100 y puede redondearse al paso que admita el dispositivo. |
| Portapapeles | Portapapeles | Desde Android 10, para enviar contenido desde el teléfono suele hacer falta la acción manual en Android. Pegar utiliza el portapapeles del destino. Compartir una nota es una operación distinta. |

El acceso a notificaciones y la accesibilidad son permisos independientes con alcance amplio. Concédelos únicamente si quieres utilizar esas funciones. El mando envía entradas. No transmite una imagen de la pantalla.

## Si el destino es una computadora con Linux

KDE TV Remote está diseñado para **enviar** acciones desde Android a Linux. El receptor en Linux usa los complementos de entrada remota, control multimedia y volumen del sistema. En Wayland el escritorio puede pedir permiso para el control remoto. Revisa el dispositivo vinculado y la solicitud antes de aceptar. La aplicación de escritorio también puede actuar como mando de otro equipo que publique esas capacidades.

## Hallazgos del análisis estático

Se leyeron ambos APK sin instalarlos. El manifiesto de KDE Connect 1.37.6 declara `MainActivity`, `KdeConnectAccessibilityService`, `RemoteKeyboardService` y el servicio de lectura de notificaciones. Entre los recursos de la aplicación están `devices_list`, `activity_device`, `activity_mousepad`, `activity_share` y `activity_mpris`. La versión de Isksks incorpora además `ui.remote.RemoteActivity`. Las dos aplicaciones requieren como mínimo API 23 y declaran API 37 como objetivo.

| Operación | Interfaz o paquete observado | Detalle que afecta al mando |
| --- | --- | --- |
| Entrada | `remotecontrol.sendCommand(a{sv})` → `kdeconnect.mousepad.request` | El receptor Android distingue teclado y ratón por la presencia de `key` o `specialKey`. Un movimiento debe incluir solo sus deltas `dx`, `dy`, sin campos de teclado. |
| Navegación | `specialKey` | Retroceso 1, Tab 2, izquierda 4, arriba 5, derecha 6, abajo 7, inicio de línea 10, Enter 12, Esc 14. Ctrl+A/C/V usa `ctrl=true` y una letra minúscula en `key`. |
| Clics en Android | `singleclick`, `middleclick`, `backclick`, `doubleclick` | Equivalen a toque, pantalla de inicio, atrás y aplicaciones recientes, respectivamente. El botón derecho es Atrás hasta Android 15 y Menú desde Android 16. |
| Desplazamiento | `scroll=true` con `dy` | En el APK 1.37.6, `KdeConnectAccessibilityService.scroll` acumula hasta 500 unidades en valor absoluto. Un valor positivo avanza en el contenido. En el receptor X11 de KDE Connect, positivo corresponde a rueda hacia arriba. |
| Multimedia | `kdeconnect.mpris.request` | El receptor de Android acepta, entre otras, las órdenes `PlayPause`, `Next`, `Previous` y la propiedad `setVolume` por reproductor. En esta versión, Android envía solicitudes de volumen del sistema a otros equipos, pero no recibe esas solicitudes para su propio volumen global. |
| Archivos, texto y enlaces | `kdeconnect.share.request` | El receptor distingue el contenido por los campos y la presencia de una carga de archivo. El portapapeles usa su propio paquete `kdeconnect.clipboard`. |

El controlador de Isksks acumula movimiento por fotograma y combina la cruceta con volumen, reproducción y atajos. Su botón de retroceso puede cerrar la ventana activa mediante Alt+F4. Además, su flujo de apagado escribe en una terminal y puede incluir una contraseña. Esas dos acciones no son necesarias para la navegación. Evita asignarlas a un gesto genérico de volver.

## Reproducción y procedencia

| APK | Paquete y versión | SHA-256 del archivo |
| --- | --- | --- |
| [KDE Connect en F-Droid](https://f-droid.org/packages/org.kde.kdeconnect_tp/) | `org.kde.kdeconnect_tp` 1.37.6 (13706), dos DEX | `a92205901130f86ca66aaad1d01efe410f2b866282125a560ae2ea224c05df54` |
| [Isksks/KDE-tv-remote](https://github.com/Isksks/KDE-tv-remote/tree/022396bb5d2f463a9da40ba4d8f7ced8d0df988a) | `org.kde.kdeconnect_tp.debug` 1.35.17-debug (13517), tres DEX | `b1c6b11785a9fab75545742ff925e38d4dc95382aefd943675d0f6a688f27ebd` |

`apksigner` verificó las firmas v1, v2 y v3 del primero y v1 y v2 del segundo. Los certificados son distintos. Esta comprobación no acredita que el APK de depuración sea una publicación oficial de KDE. Los APK no se distribuyen con Orbit.

Para repetir la lectura en un directorio temporal con Android Build Tools, Git y JADX 1.5.7, usa estos pasos. Si la versión ya rotó fuera del repositorio principal de F-Droid, busca el mismo archivo en su archivo histórico y verifica el hash.

```bash
curl -fLO https://f-droid.org/repo/org.kde.kdeconnect_tp_13706.apk
git clone https://github.com/Isksks/KDE-tv-remote.git tv
git -C tv checkout --detach 022396bb5d2f463a9da40ba4d8f7ced8d0df988a
git clone --depth=1 --branch v1.37.6 https://github.com/KDE/kdeconnect-android.git android
for apk in org.kde.kdeconnect_tp_13706.apk tv/kdeconnect-android-debug.apk
do
    sha256sum "$apk"
    apksigner verify --verbose --print-certs "$apk"
    aapt2 dump badging "$apk" | head -3
    aapt2 dump xmltree --file AndroidManifest.xml "$apk" > "$apk.manifest"
    aapt2 dump resources "$apk" > "$apk.resources"
    jadx -j 4 -r -d "$apk.src" "$apk"
done
```

JADX informó errores en la reconstrucción global de ambas aplicaciones. Se verificaron las ramas relevantes en el código obtenido de los DEX y se contrastaron con el código fuente. Las clases principales revisadas no contenían métodos marcados por JADX como imposibles de reconstruir. El análisis no demuestra una conexión física ni una compilación idéntica byte por byte.

- [KDE Connect Android 1.37.6](https://github.com/KDE/kdeconnect-android/tree/bd357fe922c3a8578d7277369a4b682ed5e3280b/src/main/java/org/kde/kdeconnect) contiene `KdeConnectAccessibilityService`, `MouseReceiverPlugin`, `RemoteKeyboardPlugin`, `RemoteKeyboardIMEPlugin`, `MprisReceiverPlugin` y `SystemVolumePlugin`. La rama de desarrollo consultada ya indicaba 1.37.8. Para contrastar el APK se usó la etiqueta 1.37.6.
- [Controlador del mando de Isksks](https://github.com/Isksks/KDE-tv-remote/tree/022396bb5d2f463a9da40ba4d8f7ced8d0df988a/src/main/java/org/kde/kdeconnect/ui/remote/controller) contiene `RemoteController` y `RemoteViewModel`.
- [Complementos de KDE Connect para Linux](https://github.com/KDE/kdeconnect-kde/tree/e9914861b9bca319aef9d2b0cb516cdeb9812a6b/plugins) contiene las interfaces de `remotecontrol`, `remotekeyboard`, `mousepad`, `mprisremote` y `remotesystemvolume`.
