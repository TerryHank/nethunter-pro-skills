"""Example offline model. Replace only this and the view for a different product."""
from pathlib import Path
import json
import os
import tempfile


def read_state(file: Path) -> int:
    try:
        raw = file.read_text(encoding='utf8')
    except FileNotFoundError:
        return 0
    obj = json.loads(raw)
    if not isinstance(obj, dict) or type(obj.get('count')) is not int or obj['count'] < 0:
        raise ValueError('invalid saved value')
    return obj['count']


def write_state(file: Path, value: int):
    if type(value) is not int or value < 0:
        raise ValueError('invalid value')
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=file.parent,
                                         prefix='.counter-', delete=False) as out:
            temp = Path(out.name)
            json.dump({'count': value}, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, file)
        temp = None
        return read_state(file)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
