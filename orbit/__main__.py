# SPDX-License-Identifier: GPL-3.0-only
import argparse
import importlib
import json
import os
import sys
from . import __version__


def main():
    parser = argparse.ArgumentParser(prog="orbit", description="Equipo y mando de KDE Connect")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--qt", action="store_true", help="Usar Qt Quick")
    group.add_argument("--gtk", action="store_true", help="Usar GTK 4 y libadwaita")
    group.add_argument("--status", action="store_true", help="Leer el estado en JSON y salir")
    parser.add_argument("--demo", action="store_true", help="Simular equipos sin conexión")
    parser.add_argument("--mando", action="store_true", help="Abrir el mando directamente")
    parser.add_argument("--version", action="version", version="Orbit " + __version__)
    parser.add_argument("--perfil", choices=("auto", "android", "linux"), default="auto",
                        help="Adaptar Inicio, Volver y la rueda al sistema del receptor")
    args = parser.parse_args()
    if args.mando:
        os.environ["ORBIT_PAGE"] = "mando"
    if args.demo:
        from .demo import Demo
        client = Demo()
    else:
        try:
            from .client import Client
        except ImportError as e:
            sys.exit(f"Se requiere Python con PyGObject y Gio ({e}). Revisa el README.")
        client = Client(args.perfil, lazy=not args.status)
    try:
        if args.status:
            if not args.demo:
                if not client.ready.wait(8):
                    sys.exit("El servicio de KDE Connect no responde.")
            state = client.poll()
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
