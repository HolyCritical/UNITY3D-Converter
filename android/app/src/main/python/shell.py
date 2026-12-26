"""Runs the converter inside the Android app.

MainActivity calls start() once, shows the page it returns, and hands over the
packs the user picks.
"""

import os
import pkgutil
import secrets
import shutil
import threading

from flask import Response, abort, jsonify, request
from java import jclass
from u3dconv import __version__, web

KEY = secrets.token_hex(16)
PAGE = pkgutil.get_data("u3dconv", "webui.html")
WorkService = jclass("io.github.holycritical.u3dconverter.WorkService")

_url = None
_convert = web.Job.run


def start(folder):
    """Start the server and return the address of the page."""
    global _url
    if _url is None:
        server, port = web._bind("127.0.0.1")
        if server is None:
            raise OSError("no free port on this device")
        # Jobs do not survive the app being closed, so whatever is left is junk.
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        web.Job.folder = folder
        web.Job.run = run
        web.APP.before_request(app_only)
        web.APP.view_functions["index"] = lambda: Response(PAGE, mimetype="text/html")
        web.APP.view_functions["start"] = opening
        threading.Thread(target=server.serve_forever, daemon=True).start()
        _url = f"http://127.0.0.1:{port}/"
    return _url


def app_only():
    if not secrets.compare_digest(request.cookies.get("key", ""), KEY):
        abort(403)


def opening():
    """Version, plus the job to return to if Android had closed the page."""
    busy = [j.id for j in web.JOBS.values() if j.phase in ("converting", "packing", "done")]
    return jsonify({"version": __version__, "open": busy[-1] if busy else None})


def run(job, block):
    from com.chaquo.python import Python
    app = Python.getPlatform().getApplication()
    WorkService.busy(app, True)
    try:
        _convert(job, block)
    finally:
        WorkService.busy(app, False)


def adopt(name, folder):
    """Make a job from a folder of files the app has copied in."""
    job = web.Job(name=name)
    if os.path.isdir(folder):
        os.rmdir(job.upload)
        os.rename(folder, job.upload)
    return job.id


def result(job_id):
    return web.JOBS[job_id].zip


def remove(folder):
    shutil.rmtree(folder, ignore_errors=True)
