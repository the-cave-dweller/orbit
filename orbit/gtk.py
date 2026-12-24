# SPDX-License-Identifier: GPL-3.0-only
"""GTK 4 / libadwaita frontend. The only network-facing object is the shared client."""

import os
from pathlib import Path

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango


HERE = Path(__file__).parent
CENTER = Gtk.Align.CENTER
VERTICAL = Gtk.Orientation.VERTICAL


def box(*children, vertical=False, gap=8, **kwargs):
    row = Gtk.Box(spacing=gap, **kwargs)
    if vertical:
        row.set_orientation(VERTICAL)
    for widget in children:
        row.append(widget)
    return row


def icon(name, size=18):
    return Gtk.Image(icon_name=name + "-symbolic", pixel_size=size)


def label(text="", *styles, wrap=False, **kwargs):
    widget = Gtk.Label(label=text, xalign=0, css_classes=styles, **kwargs)
    if wrap:
        widget.set_wrap(True)
        widget.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    else:
        widget.set_ellipsize(Pango.EllipsizeMode.END)
        widget.set_single_line_mode(True)
    return widget


def heading(symbol, title, *end):
    glyph = icon(symbol)
    glyph.add_css_class("lx-accent")
    return box(glyph, label(title, "heading", hexpand=True), *end)


def card(*items, **kwargs):
    return box(*items, vertical=True, gap=12, css_classes=["card", "lx-card"], **kwargs)


def named(widget, text):
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])
    widget.set_tooltip_text(text)
    return widget


def button(text, callback, *, symbol=None, show_text=False, styles=(), repeat=False):
    widget = Gtk.Button(css_classes=["lx-control", *styles])
    if symbol and show_text:
        widget.set_child(box(icon(symbol, 16), label(text), halign=CENTER, gap=6))
    elif symbol:
        widget.set_child(icon(symbol))
    else:
        widget.set_label(text)
    named(widget, text)
    if repeat:
        Repeater(widget, callback)
    else:
        widget.connect("clicked", lambda *_: callback())
    return widget


class Repeater:
    """Keep GtkButton semantics for keyboard, focus and gesture cancellation."""

    def __init__(self, widget, callback):
        self.widget = widget
        self.callback = callback
        self.timer = 0
        self.repeated = False
        widget.connect("state-flags-changed", self.flags)
        widget.connect("clicked", self.clicked)
        widget.connect("unmap", self.stop)

    def stop(self, *_):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def flags(self, widget, previous):
        was = previous & Gtk.StateFlags.ACTIVE
        now = widget.get_state_flags() & Gtk.StateFlags.ACTIVE
        if now and not was:
            self.repeated = False
            self.timer = GLib.timeout_add(350, self.tick)
        elif not now or not widget.is_sensitive():
            self.stop()

    def tick(self):
        self.timer = 0
        if (self.widget.get_mapped() and self.widget.is_sensitive()
                and self.widget.get_state_flags() & Gtk.StateFlags.ACTIVE):
            self.callback()
            self.repeated = True
            self.timer = GLib.timeout_add(105, self.tick)
        return GLib.SOURCE_REMOVE

    def clicked(self, *_):
        if not self.repeated:
            self.callback()
        self.repeated = False


class Selector(Gtk.MenuButton):
    """Keep arbitrary device names out of markup and constrain long names."""

    def __init__(self, title, child, on_select):
        super().__init__(child=child, always_show_arrow=True)
        named(self, title)
        self.on_select = on_select
        self.items = None
        self.viewport = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER, max_content_height=320,
            propagate_natural_height=True, min_content_width=214)
        self.set_popover(Gtk.Popover(child=self.viewport))

    def fill(self, items, current):
        if self.items == (items, current):
            return
        self.items = items, current
        choices = box(vertical=True, gap=2)
        for ident, title, status in items:
            name = label(title, max_width_chars=23)
            lines = box(name, vertical=True, gap=2, hexpand=True)
            if status:
                lines.append(label(status, "caption", "dim-label"))
            row = box(lines)
            if ident == current:
                row.append(icon("object-select"))
            entry = Gtk.Button(child=row, css_classes=["flat", "lx-control"])
            entry.connect("clicked", self.choose, ident)
            choices.append(entry)
        self.viewport.set_child(choices)
        self.set_sensitive(bool(items))

    def choose(self, _, ident):
        self.popdown()
        self.on_select(ident)


class Trackpad(Gtk.Box):
    def __init__(self, send):
        super().__init__(spacing=0, vexpand=True, height_request=144, css_classes=["lx-pad"])
        self.send = send
        self.set_cursor_from_name("crosshair")
        self.hint = box(icon("input-touchpad", 30),
                        label("Desliza para mover", "heading", halign=CENTER),
                        label("Toca para hacer clic", "caption", halign=CENTER),
                        vertical=True, gap=5, hexpand=True, valign=CENTER, can_target=False)
        self.append(self.hint)
        self.rail = box(icon("go-up"), icon("go-down"), vertical=True,
                        homogeneous=True, width_request=44, css_classes=["lx-rail"])
        self.rail.set_cursor_from_name("ns-resize")
        named(self.rail, "Desplazar la página remota")
        self.append(self.rail)
        drag = Gtk.GestureDrag(button=1)
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", self.move)
        drag.connect("drag-end", self.end)
        self.add_controller(drag)
        for index, action in ((3, "right"), (2, "middle")):
            click = Gtk.GestureClick(button=index)
            click.connect("pressed", lambda *_, value=action: send("click", value))
            self.add_controller(click)
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self.scroll)
        self.add_controller(scroll)

    def begin(self, gesture, x, y):
        self.uid = self.get_root().state["selected"]
        self.x = self.y = 0
        self.dragging = False
        self.scrolling = x >= self.get_width() - self.rail.get_allocated_width()
        self.direction = -1 if y < self.get_height() / 2 else 1
        # Claim this sequence before the surrounding scroller starts moving.
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def move(self, _, x, y):
        if self.get_root().state["selected"] != self.uid:
            return
        if self.scrolling:
            steps = int((y - self.y) / 15)
            if steps:
                self.dragging = True
                self.y += steps * 15
                self.send("scroll", steps)
            return
        if not self.dragging and x*x + y*y < 9:
            return
        self.dragging = True
        self.hint.set_opacity(0.3)
        x, y = x * 1.5, y * 1.5
        dx, dy = round(x) - self.x, round(y) - self.y
        self.x, self.y = round(x), round(y)
        if dx or dy:
            self.send("move", (dx, dy))

    def end(self, gesture, *_):
        self.hint.set_opacity(1.0)
        if not self.get_mapped() or self.uid != self.get_root().state["selected"]:
            return
        # Mouse gestures have no GdkEventSequence. The GI binding rejects None.
        sequence = gesture.get_last_updated_sequence()
        if sequence is not None and gesture.get_sequence_state(sequence) == Gtk.EventSequenceState.DENIED:
            return
        if not self.dragging and self.is_sensitive():
            if self.scrolling:
                self.send("scroll", self.direction)
            else:
                self.send("click", "left")

    def scroll(self, _, _dx, dy):
        if dy:
            self.send("scroll", -1 if dy < 0 else 1)
        return True


def status(device):
    if device["incoming"]:
        return "Solicitud recibida"
    if device["outgoing"]:
        return "Esperando confirmación"
    if not device["online"]:
        return "Sin conexión"
    return "Conectado" if device["paired"] else "Disponible para vincular"


class Window(Adw.ApplicationWindow):
    def __init__(self, application, client):
        super().__init__(application=application, title="Orbit",
                         default_width=int(os.getenv("ORBIT_WIDTH", "860")),
                         default_height=int(os.getenv("ORBIT_HEIGHT", "700")),
                         width_request=320, height_request=360)
        self.client = client
        self.state = {}
        self.device = None
        self.capabilities = {}
        self.dialog_open = False
        self.target_revision = 0
        self.overlay = Adw.ToastOverlay()
        self.set_content(self.overlay)
        self.styles = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(self.get_display(), self.styles,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        manager = Adw.StyleManager.get_default()
        manager.connect("notify::dark", self.theme)
        self.theme(manager)

        self.narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 670sp"))
        self.add_breakpoint(self.narrow)
        toolbar = Adw.ToolbarView()
        self.overlay.set_child(toolbar)
        bar = Adw.HeaderBar()
        title = box(Gtk.Label(label="Orbit", css_classes=["title"]), gap=0,
                    vertical=True, valign=CENTER)
        if getattr(client, "demo", False):
            title.append(Gtk.Label(label="Modo de prueba", css_classes=["caption", "lx-accent"]))
        bar.set_title_widget(box(Gtk.Image(file=str(HERE / "orbit.svg"), pixel_size=26), title))
        self.narrow.add_setter(bar, "decoration-layout", ":close")
        bar.pack_start(self.action("Buscar equipos", "refresh", symbol="view-refresh", styles=["flat"]))
        toolbar.add_top_bar(bar)

        self.pages = Gtk.Stack(hhomogeneous=False, vhomogeneous=False,
                               transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.pages.add_named(self.equipment(), "equipo")
        self.pages.add_named(self.remote(), "mando")
        self.error = label("", "error", wrap=True)
        self.retry = self.action("Reintentar", "refresh")
        self.retry.set_valign(CENTER)
        self.problem = box(self.error, self.retry, visible=False)
        self.error.set_hexpand(True)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                         child=self.pages, vexpand=True)
        self.scroll.set_kinetic_scrolling(True)
        self.pages.set_margin_bottom(18)
        self.pages.set_margin_top(4)
        self.pages.set_margin_start(4)
        self.pages.set_margin_end(4)
        content = box(self.switchboard(), self.problem, self.scroll, gap=12, vertical=True,
                      margin_start=12, margin_end=12, margin_top=10)
        toolbar.set_content(Adw.Clamp(child=content, maximum_size=812, tightening_threshold=760))

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.keypress)
        self.add_controller(keys)
        self.poll()
        self.timer = GLib.timeout_add(90, self.poll)
        self.connect("close-request", self.closing)
        if os.getenv("ORBIT_CAPTURE"):
            GLib.timeout_add(1100, self.capture)

    def theme(self, manager, *_):
        if manager.get_dark():
            self.add_css_class("lx-dark")
        else:
            self.remove_css_class("lx-dark")
        self.styles.load_from_path(str(HERE / "gtk.css"))

    def closing(self, *_):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        return False

    def capture(self):
        # Render only this application, never the desktop or other windows.
        try:
            snap = Gtk.Snapshot()
            paintable = Gtk.WidgetPaintable.new(self)
            paintable.snapshot(snap, self.get_width(), self.get_height())
            texture = self.get_renderer().render_texture(snap.to_node())
            if not texture.save_to_png(os.environ["ORBIT_CAPTURE"]):
                raise OSError("Error al guardar la captura")
        finally:
            self.close()
        return GLib.SOURCE_REMOVE

    def adaptive(self, *children, gap=14):
        row = box(*children, homogeneous=True, gap=gap)
        self.narrow.add_setter(row, "orientation", VERTICAL)
        self.narrow.add_setter(row, "homogeneous", False)
        return row

    def action(self, text, action, value=None, *, cap=None, **kwargs):
        def activate():
            if action == "clipboard" and getattr(self.client, "direct", False):
                selected = self.state["selected"]
                def read(clipboard, result):
                    try:
                        content = clipboard.read_text_finish(result)
                    except GLib.Error:
                        content = None
                    if selected == self.state["selected"]:
                        self.client.send("clipboard", content)
                self.get_clipboard().read_text_async(None, read)
            else:
                self.client.send(action, value)
        widget = button(text, activate, **kwargs)
        return self.gate(widget, cap) if cap else widget

    def gate(self, widget, capability):
        self.capabilities.setdefault(capability, []).append(widget)
        return widget

    def switchboard(self):
        self.device_icon = icon("computer", 24)
        self.device_icon.add_css_class("lx-accent")
        self.name = label("", "heading")
        self.status = label("", "caption")
        self.bat_text = label("", "caption")
        self.bat_icon = icon("battery-good", 18)
        self.battery = box(self.bat_icon, self.bat_text, gap=4)
        summary = box(self.device_icon, box(self.name, self.status, vertical=True, gap=2,
                                         hexpand=True), self.battery, gap=10)
        self.devices = Selector("Cambiar equipo", summary, lambda value: self.client.send("select", value))
        self.devices.add_css_class("lx-device")
        self.devices.set_hexpand(True)
        self.tabs = box(homogeneous=True, gap=4, valign=CENTER, css_classes=["lx-tabs"])
        first = None
        for page, title, symbol in (("equipo", "Equipo", "computer"), ("mando", "Mando", "input-touchpad")):
            tab = Gtk.ToggleButton(child=box(icon(symbol, 16), Gtk.Label(label=title), halign=CENTER))
            tab.set_group(first)
            first = first or tab
            tab.connect("toggled", self.change_page, page)
            self.tabs.append(tab)
            tab.set_active(page == os.getenv("ORBIT_PAGE", "equipo").lower())
        result = box(self.devices, self.tabs, gap=14, margin_start=4, margin_end=4)
        self.narrow.add_setter(result, "orientation", VERTICAL)
        self.narrow.add_setter(result, "spacing", 8)
        return result

    def change_page(self, tab, page):
        if tab.get_active():
            self.pages.set_visible_child_name(page)
            if page != "mando":
                self.physical.set_active(False)
            self.scroll.get_vadjustment().set_value(0)

    def equipment(self):
        self.empty_title = label("", "title-2", halign=CENTER, max_width_chars=38)
        self.empty_info = label("", "dim-label", halign=CENTER, wrap=True, justify=Gtk.Justification.CENTER,
                                max_width_chars=42)
        self.local = label("", "caption", "dim-label", halign=CENTER)
        self.verification = label("", "title-2", "monospace", halign=CENTER, selectable=True,
                                  wrap=True, justify=Gtk.Justification.CENTER)
        self.pair = self.action("Vincular equipo", "pair", styles=["lx-primary", "pill"])
        self.reject = self.action("Rechazar", "reject", styles=["pill"])
        self.accept = self.action("Aceptar", "accept", styles=["lx-primary", "pill"])
        self.search = self.action("Buscar equipos", "refresh", styles=["lx-primary", "pill"])
        self.forget = button("Desvincular", self.unpair, styles=["flat", "error"])
        self.connection_icon = icon("network-wireless", 44)
        self.connection_icon.add_css_class("lx-hero")
        self.pairing = box(self.pair, self.reject, self.accept, self.search, halign=CENTER)
        self.summary = card(box(self.connection_icon, halign=CENTER), self.empty_title,
                            self.empty_info, self.verification, self.pairing, self.local)
        self.summary.set_margin_top(4)
        self.summary.add_css_class("lx-connection")
        self.tools = card(heading("network-wired", "Conexión"),
                          self.action("Enviar un ping", "ping", cap="ping", symbol="network-wireless",
                                      show_text=True),
                          self.action("Hacer sonar", "ring", cap="ring", symbol="audio-volume-high",
                                      show_text=True), self.forget)
        self.share_entry, entry = self.entry("Texto o enlace", "share")
        self.sharing = card(heading("send-to", "Compartir"), self.gate(entry, "share"),
                            self.gate(button("Enviar archivo", self.pick_file, symbol="document-send",
                                             show_text=True), "share"))
        self.clipboard = self.action("Enviar portapapeles", "clipboard", cap="clipboard",
                                     symbol="edit-paste", show_text=True)
        self.sharing.append(self.clipboard)
        self.linked = self.adaptive(self.tools, self.sharing)
        return box(self.summary, self.linked, vertical=True, gap=16, valign=Gtk.Align.START)

    def entry(self, placeholder, action):
        field = Gtk.Entry(placeholder_text=placeholder, hexpand=True, width_chars=6)
        field.update_property([Gtk.AccessibleProperty.LABEL], [placeholder])
        def send():
            text = field.get_text()
            if text:
                self.client.send(action, text)
                field.set_text("")
        field.connect("activate", lambda *_: send())
        submit = button("Enviar", send, symbol="send-to", styles=["lx-primary"])
        submit.set_sensitive(False)
        field.connect("changed", lambda entry: submit.set_sensitive(bool(entry.get_text())))
        return field, box(field, submit)

    def unpair(self):
        revision = self.target_revision
        dialog = Adw.AlertDialog(heading="¿Desvincular equipo?",
                                 body="Para volver a usar " + self.device["name"] + " tendrás que vincularlo de nuevo.")
        dialog.set_body_use_markup(False)
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("forget", "Desvincular")
        dialog.set_close_response("cancel")
        dialog.set_default_response("cancel")
        dialog.set_response_appearance("forget", Adw.ResponseAppearance.DESTRUCTIVE)
        def response(_, result):
            self.dialog_open = False
            if result == "forget":
                if revision == self.target_revision:
                    self.client.send("unpair")
                else:
                    self.toast("Cambió el equipo de destino. Vuelve a confirmar la desvinculación.")
        dialog.connect("response", response)
        self.dialog_open = True
        dialog.present(self)

    def pick_file(self):
        revision = self.target_revision
        def chosen(dialog, result):
            self.dialog_open = False
            try:
                local_file = dialog.open_finish(result)
            except GLib.Error as exc:
                if exc.matches(Gtk.DialogError.quark(), Gtk.DialogError.FAILED):
                    self.toast(exc.message)
                return
            if revision != self.target_revision:
                self.toast("Cambió el equipo de destino. Selecciona otra vez el archivo.")
            elif not local_file.get_path():
                self.toast("Elige un archivo local.")
            else:
                self.client.send("file", local_file.get_path())
        self.dialog_open = True
        Gtk.FileDialog(title="Enviar archivo").open(self, None, chosen)

    def remote(self):
        self.help = label("", "lx-note", wrap=True)
        navigation = self.gate(self.dpad(), "input")
        pointer = self.gate(self.pointer(), "input")
        keyboard = self.gate(self.keyboard(), "input")
        return box(self.help, self.adaptive(navigation, pointer),
                   self.adaptive(self.multimedia(), keyboard),
                   vertical=True, gap=14, valign=Gtk.Align.START)

    def dpad(self):
        self.profile_name = Gtk.Label(label="Auto", css_classes=["caption"])
        self.profile = Selector("Perfil de Inicio, Volver y desplazamiento", self.profile_name,
                                lambda value: self.client.send("profile", value))
        self.profile.add_css_class("lx-profile")
        self.physical = named(Gtk.ToggleButton(child=icon("input-keyboard"), css_classes=["lx-hotkey"]),
                              "Usar flechas, Intro, Escape y espacio del teclado físico")
        self.physical.connect("toggled", self.keyboard_hint)
        title = heading("go-jump", "Navegación", self.profile, self.physical)
        self.narrow.add_setter(title.get_first_child(), "visible", False)
        keys = Gtk.Grid(halign=CENTER, valign=CENTER, vexpand=True, css_classes=["lx-ring"],
                        row_homogeneous=True, column_homogeneous=True)
        for col, row, key, text, symbol in [
                (1, 0, "up", "Arriba", "go-up"), (1, 2, "down", "Abajo", "go-down"),
                (0, 1, "left", "Izquierda", "go-previous"), (2, 1, "right", "Derecha", "go-next")]:
            keys.attach(self.action(text, "key", key, symbol=symbol, repeat=True,
                                    styles=["lx-arrow", "flat"]), col, row, 1, 1)
        keys.attach(self.action("OK", "key", "enter", styles=["lx-primary", "lx-ok"]), 1, 1, 1, 1)
        lower = box(self.action("Volver", "key", "back", symbol="edit-undo", show_text=True),
                    self.action("Inicio", "key", "home", symbol="go-home", show_text=True),
                    homogeneous=True)
        panel = card(title, keys, lower)
        panel.set_spacing(8)
        return panel

    def pointer(self):
        self.double = self.action("Doble clic", "click", "double", styles=["lx-tight"])
        clicks = box(self.action("Clic", "click", "left"), self.double,
                     self.action("Derecho", "click", "right", styles=["lx-tight"]), homogeneous=True, gap=6)
        return card(heading("input-touchpad", "Panel táctil"), Trackpad(self.client.send), clicks)

    def keyboard(self):
        self.type_entry, row = self.entry("Escribir en el equipo", "type")
        shortcuts = box(*(self.action(text, "key", key)
                          for text, key in [("Ctrl+A", "select_all"), ("Ctrl+C", "copy"), ("Ctrl+V", "paste")]),
                        homogeneous=True, gap=6)
        special = box(self.action("Tab", "key", "tab"), self.action("Espacio", "key", "space"),
                      self.action("Borrar", "key", "delete", repeat=True), homogeneous=True, gap=6)
        return card(heading("input-keyboard", "Teclado"), row, shortcuts, special)

    def multimedia(self):
        self.player_name = label("", max_width_chars=14)
        self.players = Selector("Elegir reproductor", self.player_name,
                                lambda value: self.client.send("player", value))
        self.players.set_has_frame(False)
        self.track = label("", "dim-label")
        self.play = self.action("Reproducir o pausar", "media", "PlayPause",
                                symbol="media-playback-start", styles=["lx-primary"])
        controls = box(self.action("Anterior", "media", "Previous", symbol="media-skip-backward"),
                       self.play, self.action("Siguiente", "media", "Next", symbol="media-skip-forward"),
                       homogeneous=True)
        self.gate(controls, "media")
        self.mute = self.action("Silenciar o activar el sonido", "mute", symbol="audio-volume-high")
        self.level = label("", "heading", halign=CENTER, hexpand=True)
        quieter = self.action("Bajar volumen", "volume", -5, repeat=True)
        louder = self.action("Subir volumen", "volume", 5, repeat=True)
        quieter.set_child(Gtk.Label(label="−", css_classes=["title-3"]))
        louder.set_child(Gtk.Label(label="+", css_classes=["title-3"]))
        volume = box(self.mute, quieter, self.level, louder)
        self.gate(volume, "volume")
        return card(heading("audio-speakers", "Multimedia", self.players), self.track, controls, volume)

    def keyboard_hint(self, toggle):
        if toggle.get_active():
            self.toast("Usa las flechas, Intro, Escape y espacio en esta ventana.")

    def keypress(self, _, key, _code, modifiers):
        if (self.pages.get_visible_child_name() != "mando" or not self.physical.get_active()
                or not self.physical.is_sensitive() or self.dialog_open
                or any(menu.get_popover().get_visible() for menu in (self.devices, self.players, self.profile))
                or isinstance(self.get_focus(), Gtk.Editable)
                or modifiers & Gtk.accelerator_get_default_mod_mask()):
            return False
        mapping = {Gdk.KEY_Up: "up", Gdk.KEY_Down: "down", Gdk.KEY_Left: "left",
                   Gdk.KEY_Right: "right", Gdk.KEY_Return: "enter", Gdk.KEY_KP_Enter: "enter",
                   Gdk.KEY_Escape: "back", Gdk.KEY_space: "space"}
        if key in mapping:
            self.client.send("key", mapping[key])
            return True
        return False

    def toast(self, text):
        self.overlay.add_toast(Adw.Toast(title=text, use_markup=False, timeout=3))

    def poll(self):
        state = self.client.poll()
        if state is not None:
            self.render(state)
        for message in self.client.messages():
            self.toast(message)
        return GLib.SOURCE_CONTINUE

    def render(self, state):
        if self.state.get("selected") != state["selected"]:
            self.target_revision += 1
            self.profile.popdown()
            self.players.popdown()
            self.type_entry.set_text("")
            self.share_entry.set_text("")
            self.physical.set_active(False)
        self.state = state
        device = next((d for d in state["devices"] if d["id"] == state["selected"]), None)
        self.device = device
        self.error.set_text(state["error"])
        self.problem.set_visible(bool(state["error"]))
        self.devices.fill([(d["id"], d["name"], status(d)) for d in state["devices"]], state["selected"])
        self.name.set_text(device["name"] if device else "Sin equipo seleccionado")
        self.name.set_tooltip_text(device["name"] if device else "")
        self.status.set_text(status(device) if device else "Buscar en la red local")
        kind = device["type"] if device else ""
        symbol = {"phone": "phone", "tablet": "tablet", "tv": "tv", "desktop": "computer"}.get(kind, "computer")
        self.device_icon.set_from_icon_name(symbol + "-symbolic")
        connected = bool(device and device["paired"] and device["online"])
        if connected:
            self.status.add_css_class("lx-accent")
        else:
            self.status.remove_css_class("lx-accent")
        battery = state["battery"]
        self.battery.set_visible(battery >= 0)
        if battery >= 0:
            level = min(100, 10 * (battery // 10))
            suffix = "-charging" if state["charging"] else ""
            icon_name = f"battery-level-{level}{suffix}-symbolic"
            if not Gtk.IconTheme.get_for_display(self.get_display()).has_icon(icon_name):
                condition = "low" if battery < 25 else "good" if battery < 85 else "full"
                icon_name = f"battery-{condition}{suffix}-symbolic"
            self.bat_icon.set_from_icon_name(icon_name)
            self.bat_text.set_text(f"{battery} %")
        self.update_link(device, connected)
        caps = set(state["caps"])
        for cap, widgets in self.capabilities.items():
            for widget in widgets:
                widget.set_sensitive(cap in caps)
        self.help.set_visible("input" not in caps)
        if "input" not in caps:
            self.physical.set_active(False)
            self.help.set_text("Activa la recepción de entrada en el otro equipo. En Android, habilita "
                               "KDE Connect en Accesibilidad." if connected else
                               "Vincula un equipo en línea para usar el mando.")
        profile = state.get("profile", "auto")
        names = {"auto": "Auto", "android": "Android", "linux": "Linux"}
        self.profile.fill([(key, name, "") for key, name in names.items()], profile)
        self.profile_name.set_text(names.get(profile, "Auto"))
        android = profile == "android" or (profile == "auto" and kind in ("phone", "smartphone", "tablet", "tv"))
        self.double.set_label("Recientes" if android else "Doble clic")
        named(self.double, "Aplicaciones recientes" if android else "Doble clic")
        self.players.fill([(p, p, "") for p in state["players"]], state["player"])
        self.players.set_visible(bool(state["players"]))
        self.players.set_sensitive("media" in caps)
        self.player_name.set_text(state["player"] or "Elegir")
        track = " · ".join(value for value in (state["title"], state["artist"]) if value)
        self.track.set_text(track or ("Sin título" if state["player"] else "Sin reproductor activo"))
        self.track.set_tooltip_text(track)
        self.play.set_child(icon("media-playback-pause" if state["playing"] else "media-playback-start"))
        self.mute.set_child(icon("audio-volume-muted" if state["muted"] else "audio-volume-high"))
        self.mute.set_sensitive(state["can_mute"])
        self.level.set_text(f'{state["volume"]} %' if state["volume"] >= 0 else "—")
        self.level.set_tooltip_text(state["volume_label"])

    def update_link(self, device, connected):
        paired = bool(device and device["paired"])
        incoming = bool(device and device["incoming"])
        outgoing = bool(device and device["outgoing"])
        online = bool(device and device["online"])
        local_name = self.state["local"]
        self.local.set_text("Este equipo · " + local_name if local_name else "")
        self.linked.set_visible(paired)
        self.pair.set_visible(online and not (paired or incoming or outgoing))
        self.reject.set_visible(incoming or outgoing)
        self.reject.set_label("Rechazar" if incoming else "Cancelar solicitud")
        named(self.reject, self.reject.get_label())
        self.accept.set_visible(incoming)
        self.search.set_visible(not online)
        self.pairing.set_visible(incoming or outgoing or not online or not paired)
        self.verification.set_visible(bool((incoming or outgoing) and device["key"]))
        self.verification.set_text(device["key"] if device else "")
        if incoming or outgoing:
            title = status(device)
            info = "Comprueba que el código coincida en ambos equipos." if device["key"] else "Confirma la vinculación solo si reconoces el equipo."
        elif connected:
            title = device["name"]
            info = "Elige qué compartir o abre Mando para controlar este equipo."
        elif not device:
            title = "Busca tu primer equipo"
            info = "Abre KDE Connect en el otro dispositivo y conecta ambos a la misma red Wi-Fi."
        elif not online:
            title = "Equipo sin conexión"
            info = "Comprueba la red y abre KDE Connect en el otro dispositivo."
        else:
            title = device["name"]
            info = "Envía una solicitud de vinculación y confírmala en el otro equipo."
        self.empty_title.set_text(title)
        self.empty_info.set_text(info)
        self.connection_icon.set_from_icon_name(
            self.device_icon.get_icon_name() if device else "network-wireless-symbolic")


def run(client):
    app = Adw.Application(application_id="io.github.the_cave_dweller.Orbit", flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", lambda current: Window(current, client).present())
    return app.run([])
