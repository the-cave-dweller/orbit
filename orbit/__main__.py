# SPDX-License-Identifier: GPL-3.0-only
import argparse
import importlib
import json
import os
import sys
from . import __version__


def main():
    parser = argparse.ArgumentParser(prog="orbit", description="Orbit · Equipos y mando por la red local")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--qt", action="store_true", help="Usar Qt Quick")
    group.add_argument("--gtk", action="store_true", help="Usar GTK 4 y libadwaita")
    group.add_argument("--status", action="store_true", help="Leer el estado en JSON y salir")
    parser.add_argument("--demo", action="store_true", help="Simular equipos sin conexión")
    parser.add_argument("--mando", action="store_true", help="Abrir el mando directamente")
    parser.add_argument("--version", action="version", version="Orbit " + __version__)
    parser.add_argument("--perfil", choices=("auto", "android", "linux"), default="auto",
                        help="Adaptar Inicio, Volver y la rueda al sistema del receptor")
    group.add_argument("--stop-service", action="store_true", help="Detener el servicio local de Orbit")
    group.add_argument("--service", action="store_true", help="Ejecutar el servicio de red de Orbit")
    group.add_argument("--import-kdeconnect", action="store_true", help="Importar la identidad local antes del primer inicio")
    parser.add_argument("--kdeconnect", action="store_true", help="Utilizar el servicio de KDE Connect en vez de Orbit")
    args = parser.parse_args()
    if args.import_kdeconnect:
        from pathlib import Path
        from .identity import Identity
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
        local = Identity(import_kde=base/"kdeconnect")
        print(f"Identidad local de Orbit · {len(local.trusted)} vínculos")
        return 0
    if args.stop_service:
        from .service import stop_service
        return stop_service()
    if args.service:
        from .service import serve
        return serve()
    if args.mando:
        os.environ["ORBIT_PAGE"] = "mando"
    if args.demo:
        from .demo import Demo
        client = Demo()
    else:
        try:
            if args.kdeconnect:
                from .client import Client
            else:
                from .direct import DirectClient as Client
        except ImportError as e:
            sys.exit(f"Se requiere Python con PyGObject y Gio ({e}). Revisa el README.")
        client = Client(args.perfil, lazy=not args.status)
    try:
        if args.status:
            if not args.demo:
                if not client.ready.wait(8):
                    sys.exit("El servicio de red no responde.")
            state = client.poll()
            if getattr(client, "direct", False) and not state["error"]:
                import time
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline and not any(d["online"] for d in state["devices"]):
                    time.sleep(.1)
                    state = client.poll() or state
            for item in state["devices"]:
                item.pop("key", None)
            print(json.dumps(state, ensure_ascii=False, indent=2))
            return int(bool(state["error"]))
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        preferred = "qt" if ("kde" in desktop or "plasma" in desktop) else "gtk"
        choices = (["qt"] if args.qt else ["gtk"] if args.gtk else
                   [preferred, "gtk" if preferred == "qt" else "qt"])
        failures = []
        for backend in choices:
            try:
                ui = importlib.import_module("." + backend, __package__)
            except (ImportError, ValueError) as exc:
                failures.append(f"{backend} ({exc})")
                continue
            return ui.run(client)
        sys.exit("Faltan dependencias de interfaz. Consulta el README. " + ", ".join(failures))
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
