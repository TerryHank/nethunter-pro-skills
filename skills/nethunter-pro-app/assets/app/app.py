#!/usr/bin/python3
"""Example native GTK 4 counter. Edit the workflow and labels for the requested app."""
from pathlib import Path
import json
import os
import threading
import sys
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gtk, Gdk, Gio, GLib, Pango
from model import read_state, write_state

META = json.loads(Path(__file__).resolve().with_name('app.json').read_bytes())
CN = GLib.get_language_names()[0].lower().startswith('zh')
NAME = META['name_zh' if CN else 'name_en']


def tr(zh, en):
    return zh if CN else en


def theme(widget, style):
    widget.add_css_class(style)
    return widget


def label(text, style):
    item = theme(Gtk.Label(label=text, xalign=0, wrap=True), style)
    item.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    item.set_max_width_chars(26)
    item.set_hexpand(True)
    return item


def button(text, style, callback):
    item = theme(Gtk.Button(label=text, hexpand=True), style)
    item.set_size_request(-1, 48)
    item.connect('clicked', callback)
    return item


CSS = """
window.counter { background: #101c20; color: #f2f9f6; }
.counter .page { padding: 18px 16px; }
.counter .title { font-size: 22px; font-weight: 800; }
.counter .hint { color: #b5c9c7; font-size: 14px; }
.counter .display { background: #183933; border: 1px solid #285449; border-radius: 22px; padding: 20px; }
.counter .amount { font-size: 54px; font-weight: 800; color: #cdffde; font-feature-settings: "tnum"; }
.counter .badge { color: #91ecc4; font-weight: bold; font-size: 14px; }
.counter button { padding: 6px 9px; border-radius: 15px; box-shadow: none; background: #263a40; color: #f3faf8; }
.counter button.plus { background: #99f4c9; color: #0e302a; }
.counter button.tall { font-size: 28px; font-weight: bold; min-height: 62px; }
.counter button:active { background: #417967; color: white; }
.counter button:disabled { background: #253337; color: #9cb1b1; }
.counter .footer { padding: 12px 16px; border-top: 1px solid #304447; }
.counter .feedback { font-size: 14px; color: #a7f2d1; }
.counter .error { color: #ffcd99; }
"""


class Counter(Gtk.Application):
    def __init__(self, state_path=None, test_size=None):
        flags = Gio.ApplicationFlags.NON_UNIQUE if test_size else Gio.ApplicationFlags.FLAGS_NONE
        super().__init__(application_id=META['id'], flags=flags)
        home = os.environ.get('XDG_STATE_HOME', '')
        root = Path(home) if os.path.isabs(home) else Path.home() / '.local/state'
        self.state_path = state_path or root / META['id'] / 'state.json'
        self.test_size = test_size
        self.window = None
        self.saved = self.pending = 0
        self.busy = self.read_error = False

    def do_startup(self):
        Gtk.Application.do_startup(self)
        close = Gio.SimpleAction.new('close', None)
        close.connect('activate', lambda *_: self.window.close() if self.window else None)
        self.add_action(close)
        self.set_accels_for_action('app.close', ['<Control>q'])

    def do_activate(self):
        if self.window:
            self.window.present()
            return
        self.window = theme(Gtk.ApplicationWindow(application=self, title=NAME), 'counter')
        self.window.set_default_size(*(self.test_size or (360, 600)))
        self.window.set_decorated(not bool(self.test_size))
        self.window.connect('close-request', self.close_requested)
        provider = Gtk.CssProvider()
        if hasattr(provider, 'load_from_string'):
            provider.load_from_string(CSS)
        else:
            provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, 600)
        vertical = Gtk.Orientation.VERTICAL
        root = Gtk.Box(orientation=vertical)
        self.window.set_child(root)
        page = theme(Gtk.Box(orientation=vertical, spacing=16, valign=Gtk.Align.CENTER), 'page')
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroll.set_child(page)
        root.append(self.scroll)
        page.append(label(NAME, 'title'))
        self.card = theme(Gtk.Box(orientation=vertical, spacing=9), 'display')
        self.card.append(label(tr('本次计数', 'Current count'), 'badge'))
        self.amount = label('0', 'amount')
        self.card.append(self.amount)
        self.last = label('', 'hint')
        self.card.append(self.last)
        page.append(self.card)
        row = Gtk.Box(homogeneous=True, spacing=10)
        self.minus = button('−', 'tall', lambda *_: self.change(-1))
        self.plus = button('+', 'tall', lambda *_: self.change(1))
        self.minus.set_tooltip_text(tr('减一', 'Subtract one'))
        self.plus.set_tooltip_text(tr('加一', 'Add one'))
        self.plus.add_css_class('plus')
        row.append(self.minus)
        row.append(self.plus)
        page.append(row)
        page.append(label(tr('点按加减号调整数值。关闭后只保留已保存的计数。',
                             'Tap + or − to adjust. Only saved changes are kept when you close.'), 'hint'))
        self.footer = theme(Gtk.Box(orientation=vertical, spacing=9), 'footer')
        self.message = label('', 'feedback')
        self.footer.append(self.message)
        actions = Gtk.Box(homogeneous=True, spacing=8)
        self.revert = button(tr('还原', 'Revert'), 'revert', self.reset)
        self.save = button(tr('保存', 'Save'), 'plus', self.commit)
        actions.append(self.revert)
        actions.append(self.save)
        self.footer.append(actions)
        root.append(self.footer)
        self.load_saved()
        self.window.present()

    def load_saved(self):
        try:
            self.saved = self.pending = read_state(self.state_path)
            self.read_error = False
            self.render()
        except (OSError, ValueError):
            self.read_error = True
            self.render(tr('无法读取，已保留原文件。', 'Cannot read. Original data kept.'), True)

    def render(self, status='', error=False):
        changed = self.pending != self.saved
        editable = not self.busy and not self.read_error
        self.plus.set_sensitive(editable)
        self.minus.set_sensitive(editable and self.pending > 0)
        self.save.set_sensitive(editable and changed)
        self.revert.set_sensitive(not self.busy and (changed or self.read_error))
        self.revert.set_label(tr('重试', 'Retry') if self.read_error else tr('还原', 'Revert'))
        self.amount.set_text('—' if self.read_error else str(self.pending))
        self.last.set_text('' if self.read_error else tr('已保存 ', 'Saved ') + str(self.saved))
        self.message.set_text(status or (tr('有未保存的更改', 'Unsaved changes') if changed
                                         else tr('与本机记录一致', 'Up to date')))
        if error:
            self.message.add_css_class('error')
        else:
            self.message.remove_css_class('error')

    def change(self, delta):
        if not self.busy and not self.read_error:
            self.pending = max(0, self.pending + delta)
            self.render()

    def reset(self, *_):
        if not self.busy:
            self.load_saved()

    def commit(self, *_):
        if self.busy or self.read_error or self.pending == self.saved:
            return
        self.busy = True
        self.render(tr('正在保存…', 'Saving…'))
        value = self.pending
        def worker():
            try:
                actual = write_state(self.state_path, value)
            except (OSError, ValueError):
                actual = None
            GLib.idle_add(self.finish, value, actual)
        threading.Thread(target=worker, daemon=True).start()

    def finish(self, expected, actual):
        self.busy = False
        if actual == expected:
            self.saved = actual
            self.render(tr('已保存到本机', 'Saved on this device'))
        else:
            self.render(tr('保存未确认，请重试。', 'Save unconfirmed. Try again.'), True)
        return GLib.SOURCE_REMOVE

    def close_requested(self, *_):
        return self.busy


if __name__ == '__main__':
    raise SystemExit(Counter().run(sys.argv))
