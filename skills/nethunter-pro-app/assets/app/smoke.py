"""Exercise only this demo using a new private directory. Requires a graphical session."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import time
import traceback

from app import Counter, GLib
from model import read_state


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--width', type=int, default=360)
    parser.add_argument('--height', type=int, default=640)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='counter-test-') as temp:
        state = Path(temp) / 'state.json'
        ui = Counter(state, (args.width, args.height))
        passed = []
        until = time.monotonic() + 12

        def require(ok, message):
            if not ok:
                raise RuntimeError(message)

        def check():
            width, height = ui.window.get_width(), ui.window.get_height()
            require(width > 0 and height > 0, 'no window allocation')
            require(width <= args.width and height <= args.height, 'window exceeds requested area')
            def bounds(w):
                ok, area = w.compute_bounds(ui.window)
                require(ok, 'missing widget allocation')
                return (area.get_x(), area.get_y(), area.get_width(), area.get_height())
            for w in [ui.plus, ui.minus, ui.save, ui.revert]:
                x, y, dx, dy = bounds(w)
                require(x >= -1 and x + dx <= width + 1, 'button clipped horizontally')
                require(dy >= 44, 'button too small')
                if w in (ui.save, ui.revert):
                    require(y >= 0 and y + dy <= height + 1, 'footer out of bounds')
            require(bounds(ui.minus)[0]+bounds(ui.minus)[2] <= bounds(ui.plus)[0], 'buttons overlap')
            require(bounds(ui.scroll)[1]+bounds(ui.scroll)[3] <= bounds(ui.footer)[1]+1, 'footer overlaps scroll')
            print('layout', width, height, 'content', int(ui.scroll.get_vadjustment().get_upper()),
                  'viewport', ui.scroll.get_height(), flush=True)
            require(not ui.minus.get_sensitive() and not ui.save.get_sensitive(), 'invalid initial state')
            ui.plus.emit('clicked')
            ui.plus.emit('clicked')
            ui.minus.emit('clicked')
            require(ui.pending == 1 and ui.save.get_sensitive() and not state.exists(), 'staging failed')
            ui.revert.emit('clicked')
            require(ui.pending == 0, 'revert failed')
            ui.plus.emit('clicked')
            ui.save.emit('clicked')
            require(ui.busy and not ui.save.get_sensitive(), 'duplicate submit possible')
            yield
            while ui.busy:
                yield
            require(read_state(state) == ui.saved == 1, 'save or readback failed')
            ui.plus.emit('clicked')
            ui.revert.emit('clicked')
            require(ui.pending == 1 and not ui.save.get_sensitive(), 'reload failed')
            state.write_text('{corrupt', encoding='utf8')
            ui.load_saved()
            require(ui.read_error and not ui.save.get_sensitive(), 'bad saved state')
            require(state.read_text(encoding='utf8') == '{corrupt', 'overwrote damaged data')
            print('PASS buttons, readback, revert, invalid state', flush=True)

        def advance(iterator):
            try:
                if time.monotonic() > until:
                    raise TimeoutError('UI test timed out')
                next(iterator)
                return GLib.SOURCE_CONTINUE
            except StopIteration:
                passed.append(True)
            except Exception:
                traceback.print_exc()
            ui.quit()
            return GLib.SOURCE_REMOVE

        GLib.timeout_add(400, advance, check())
        result = ui.run([sys.argv[0]])
        return result or (0 if passed else 1)


if __name__ == '__main__':
    raise SystemExit(run())
