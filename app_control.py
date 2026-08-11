"""Open / close named apps (see config.APPS)."""

import os
import subprocess

from config import APPS


def open_app(name):
    app = APPS.get(name)
    if not app:
        return False
    if app.get("is_shell"):
        os.system(app["open"])
    else:
        try:
            os.startfile(app["open"])
        except FileNotFoundError:
            subprocess.Popen(app["open"], shell=True)
    return True


def close_app(name):
    app = APPS.get(name)
    if not app:
        return False
    os.system(f'taskkill /f /im {app["process"]}')
    return True
