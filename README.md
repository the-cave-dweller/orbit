<p align="center"><img src="orbit/orbit.svg" width="88" alt="Orbit icon"></p>

# Orbit

[![Linux packages](https://github.com/the-cave-dweller/orbit/actions/workflows/packages.yml/badge.svg?branch=main)](https://github.com/the-cave-dweller/orbit/actions/workflows/packages.yml)

**English** · [Español](README.es.md) · **[Download the latest release](https://github.com/the-cave-dweller/orbit/releases/latest)**

**Orbit connects Linux phones and desktops directly to KDE Connect devices.** Turn your phone into a remote for a living room PC, send a file from your laptop, or type on a paired device. Orbit runs its own network service. KDE Connect is optional on this side.

Choose **Qt 6 Quick** for Plasma and Plasma Mobile or **GTK 4 with libadwaita** for GNOME and Phosh. Both interfaces adapt to the window size. The current interface language is Spanish.

| Qt Quick | GTK 4 and libadwaita |
| --- | --- |
| ![Orbit remote in Qt Quick](docs/qt-mando-860.png) | ![Orbit remote in libadwaita](docs/gtk-mando-860.png) |

## What you can do

- **Pair devices.** Discover nearby devices, compare pairing codes and check the battery level when the other device reports it.
- **Share.** Send a file, link, text or the current clipboard. Ping another device or ask a paired phone to ring.
- **Use the remote.** Navigate with the directional pad, hold an arrow to repeat, slide to move the pointer and use the right edge of the touchpad to scroll.
- **Type and control playback.** Send text to a focused field, use select all, copy and paste, switch players, skip tracks and adjust volume. If the receiving device exposes only a media session, Orbit controls that player's volume.

<p align="center">
  <img src="docs/qt-equipo-360.png" width="23%" alt="Devices on a narrow Qt window">
  <img src="docs/qt-mando-360.png" width="23%" alt="Qt remote on a phone-sized screen">
  <img src="docs/gtk-equipo-360.png" width="23%" alt="Devices on a narrow GTK window">
  <img src="docs/gtk-mando-360.png" width="23%" alt="GTK remote on a phone-sized screen">
</p>

Screenshots show the local demo with sample devices.

## Run from source

Install Python 3.10 or later, PyGObject with Gio, the GIO TLS backend (`glib-networking`), the OpenSSL command line tools and one of these interfaces.

| Interface | Requirements |
| --- | --- |
| Qt | PySide6 6.8 or later, QtSvg, QtQuick, Controls, Dialogs, Layouts, Templates, Window and QtQml.WorkerScript |
| GTK | GTK 4.12 or later, libadwaita 1.5 or later and the corresponding introspection packages |

On Arch Linux and CachyOS you can install the dependencies for both interfaces with this command.

```sh
sudo pacman -S --needed git glib-networking openssl python-gobject libadwaita gtk4 pyside6 qt6-declarative qt6-svg adwaita-icon-theme
```

On Debian 13, see the [package dependencies](packaging/control). Once your dependencies are installed, start Orbit from the project directory.

```sh
git clone https://github.com/the-cave-dweller/orbit.git
cd orbit
./iniciar
```

The launcher prefers Qt on Plasma and GTK elsewhere. Use `./iniciar --qt` or `./iniciar --gtk` to choose. Try `./iniciar --demo --mando` to explore the remote without connecting to a device. Run `./iniciar --status` to inspect the local service and available devices.

## Using Orbit on its own

Orbit starts a per-user background process on first use. It discovers peers over IPv4 on the local network and exchanges KDE Connect protocol 8 packets over TLS. The service stays available after closing the window to receive files and notifications. Close all windows and run `./iniciar --stop-service` to stop it. Start it without a window with `./iniciar --service`.

- For a **new device**, open Orbit, select the other device and compare both codes before accepting a pairing.
- To **reuse existing pairings** on Linux, stop the local KDE Connect daemon and disable its autostart. Before the first normal launch, run `./iniciar --import-kdeconnect` once. Orbit copies the identity and trusted certificates locally into its own configuration. Keep both copies private. Run only one service with that identity. After migration, each copy has its own list of trusted devices.
- To use the previous D-Bus client explicitly, stop Orbit's background service and run `./iniciar --kdeconnect` with KDE Connect installed.

Received files go into the **Orbit** folder under Downloads. Files and shared links never open automatically. Orbit displays live notifications when the paired device shares them. Clipboard text only leaves Orbit when you press **Enviar portapapeles**. The remote controls a compatible receiver. Orbit does not inject incoming keystrokes or run remote commands.

## Connect a device

1. Open KDE Connect on the other device and put both devices on the same local network. On Android you can use the standard [KDE Connect app](https://kdeconnect.kde.org/).
2. Open **Equipo**, refresh the list, select a device and choose **Vincular equipo**. Compare the codes shown on both screens before accepting.
3. Open **Mando** to control the selected device. Orbit enables controls according to the plugins that KDE Connect reports.

The **Auto** profile treats phones, tablets and TVs as Android receivers. For a Linux phone or a PC running Plasma Bigscreen, select **Linux** under **Navegación**. Orbit remembers this choice per device. With the Android profile, Home opens the launcher, Back goes back and Recientes opens recent apps.

Remote input requires permission on the receiving device. Wayland may display a desktop portal prompt. On Android, mouse and keyboard input may require the KDE Connect accessibility service or its keyboard. The remote sends input while the screen stays on the other device. See the [Android guide and APK analysis](docs/Android.md) in Spanish.

## Install or package

Find your system and architecture on [GitHub Releases](https://github.com/the-cave-dweller/orbit/releases/latest). For a FuriPhone running Phosh, choose **Debian arm64 with libadwaita**. To check a download, save `SHA256SUMS` alongside it and run `sha256sum -c --ignore-missing SHA256SUMS`. Install **one** package. Choose `orbit-link-qt` for Qt Quick or `orbit-link-gtk` for GTK 4 with libadwaita. They provide the same `orbit-link` command and application menu entry.

| System | Architectures | Install Qt from the download directory |
| --- | --- | --- |
| Debian 13 | amd64, arm64 | `sudo apt install ./orbit-link-qt_*.deb` |
| Fedora 45 | x86_64, aarch64 | `sudo dnf install --allowerasing ./orbit-link-qt-*.rpm` |
| Arch Linux / CachyOS | x86_64 | `sudo pacman -U ./orbit-link-qt-*.pkg.tar.zst` |
| Alpine 3.25 / postmarketOS | x86_64, aarch64 | `apk` ↓ |

For libadwaita, replace `-qt` with `-gtk`. On postmarketOS, check that the underlying release is compatible with Alpine 3.25. The APK files are Alpine Linux packages. Download the temporary public key for the same architecture as your APK. Save both files in an empty directory and run these commands there to install without permanently trusting the key.

```sh
keys=$(mktemp -d)
cp /etc/apk/keys/*.pub ./*.rsa.pub "$keys/"
sudo apk --keys-dir "$keys" add ./orbit-link-qt-*.apk
rm -r "$keys"
```

GitHub Actions builds both variants on every change. When `main` introduces a new version in [`orbit/__init__.py`](orbit/__init__.py), all seven native builds must pass before the 14 packages are published to Releases. Existing releases keep their original files. Use `./packaging/build.sh arch` or `./packaging/build.sh deb` for local builds in `dist/`.

To install both interfaces from source for your user under `~/.local`, run `sh instalar.sh` after installing their dependencies. Find Orbit in your application menu or run `orbit-link --mando`.

## Tests

```sh
python3 -B -m unittest discover -s tests
python3 -B tests/qt_smoke.py
xvfb-run -a python3 -B tests/gtk_smoke.py
```

The interface tests use the local demo. The integration tests use KDE Connect's loopback provider, a virtual display and an isolated session bus. They cover typing, pointer motion, file transfer, media controls, system volume and unpairing. The package checks use native Linux runners and simulated devices. Physical Android devices still need testing. See [test instructions and results](docs/Pruebas.md) in Spanish.

## Credits and license

Orbit is an independent client. [BesselDSP](https://github.com/the-cave-dweller/bessel-dsp) inspired the shared backend and two native interfaces. The device and sharing workflows draw on [KDE Connect for Android](https://github.com/KDE/kdeconnect-android). [KDE TV Remote](https://github.com/Isksks/KDE-tv-remote) inspired the remote layout and touch controls. [KDE Connect for Linux](https://github.com/KDE/kdeconnect-kde) provides the optional D-Bus service and the reference receiver for integration tests.

Orbit is free software under the [GNU General Public License, version 3 only](LICENSE) (`GPL-3.0-only`).
