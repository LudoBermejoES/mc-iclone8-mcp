"""See and answer iClone's modal dialogs while they block the main thread.

A modal dialog (e.g. "Would you like to bake it?") runs a nested Qt event loop, so the
tool that opened it never returns and every main-thread tool waits behind it. A QTimer
on the GUI thread keeps firing inside that nested loop: it snapshots the open dialogs and
presses buttons queued by answer_dialog. Both tools run on the HTTP thread
("main_thread": False) and only exchange plain data with the timer.
"""
import queue
import threading
import time

try:
    from PySide2 import QtCore, QtWidgets
    import shiboken2
except ImportError:  # outside iClone (tests)
    QtCore = QtWidgets = shiboken2 = None

_SAFE_BUTTONS = {"cancel", "no", "close", "abort", "ignore", "skip"}
_CONFIRM = "ANSWER_DIALOG"
_snapshot = {"dialogs": [], "at": 0.0}
_requests = queue.Queue()
_auto = []  # standing answers armed by a tool around one native call: {"text_contains", "button"}


def _clean(text):
    return str(text).replace("&", "").strip()


def _key(widget):
    # id() of a PySide wrapper changes on every lookup; the C++ pointer is stable.
    return str(shiboken2.getCppPointer(widget)[0])


def _describe(widget):
    texts = []
    if isinstance(widget, QtWidgets.QMessageBox):
        texts = [widget.text(), widget.informativeText()]
    else:
        texts = [label.text() for label in widget.findChildren(QtWidgets.QLabel) if label.isVisible()]
    buttons = [_clean(b.text()) for b in widget.findChildren(QtWidgets.QAbstractButton) if b.isVisible() and b.isEnabled() and _clean(b.text())]
    return {"id": _key(widget), "title": widget.windowTitle(), "text": "\n".join(t for t in texts if t), "buttons": buttons}


def _open_dialogs():
    active = QtWidgets.QApplication.activeModalWidget()
    found = [w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible() and (w.isModal() or w is active)]
    if active is not None and active not in found:
        found.append(active)
    return found


def _tick():
    try:
        dialogs = _open_dialogs()
        _snapshot["dialogs"] = [_describe(w) for w in dialogs]
        _snapshot["at"] = time.time()
        for rule in list(_auto):
            result = _press(dialogs, None, rule["text_contains"], rule["button"])
            if result["status"] == "ok":
                rule["pressed"] = result["pressed"]
                _auto.remove(rule)
        while True:
            try:
                request = _requests.get_nowait()
            except queue.Empty:
                break
            request["result"] = _press(dialogs, request["dialog_id"], request["text_contains"], request["button"])
            request["done"].set()
    except Exception as error:  # never let the timer die
        _snapshot["error"] = str(error)


def _press(dialogs, dialog_id, text_contains, button):
    targets = [w for w in dialogs if (dialog_id is None or _key(w) == dialog_id) and (not text_contains or text_contains.lower() in (_describe(w)["title"] + "\n" + _describe(w)["text"]).lower())]
    if not targets:
        return {"status": "error", "message": "No open dialog matches", "dialogs": [_describe(w) for w in dialogs]}
    widget = targets[-1]
    for candidate in widget.findChildren(QtWidgets.QAbstractButton):
        if candidate.isVisible() and candidate.isEnabled() and _clean(candidate.text()).lower() == button.lower():
            described = _describe(widget)
            candidate.click()
            return {"status": "ok", "pressed": _clean(candidate.text()), "dialog": described}
    return {"status": "error", "message": "Button not found: %s" % button, "dialog": _describe(widget)}


def auto_answer(text_contains, button):
    """Arm the watcher to press `button` on the next dialog containing `text_contains`; disarm() after the call."""
    rule = {"text_contains": text_contains, "button": button, "pressed": None}
    _auto.append(rule)
    return rule


def disarm(rule):
    if rule in _auto:
        _auto.remove(rule)


def _start_watcher():
    app = QtWidgets.QApplication.instance()
    old = getattr(app, "_mc_iclone8_dialog_timer", None)
    if old is not None:
        old.stop()
    timer = QtCore.QTimer()
    timer.setInterval(250)
    timer.timeout.connect(_tick)
    timer.start()
    app._mc_iclone8_dialog_timer = timer  # keep it alive across module reloads


def get_open_dialogs(_args):
    if QtWidgets is None:
        return {"available": False, "dialogs": []}
    return {"available": True, "dialogs": list(_snapshot["dialogs"]), "age_s": round(time.time() - _snapshot["at"], 2)}


def answer_dialog(args):
    if QtWidgets is None:
        raise RuntimeError("Dialog control needs PySide2 inside iClone")
    button = str(args["button"])
    if _clean(button).lower() not in _SAFE_BUTTONS and args.get("confirm") != _CONFIRM:
        raise ValueError("Pressing '%s' may change the scene; pass confirm='%s' when the user asked for it (Cancel/No/Close need no confirm)" % (button, _CONFIRM))
    request = {"dialog_id": args.get("dialog_id"), "text_contains": args.get("text_contains"), "button": _clean(button), "done": threading.Event()}
    _requests.put(request)
    if not request["done"].wait(float(args.get("timeout_s", 5))):
        raise TimeoutError("The dialog watcher did not answer; the GUI thread may be blocked outside a Qt event loop")
    return request["result"]


def register(registry):
    if QtWidgets is not None and QtWidgets.QApplication.instance() is not None:
        _start_watcher()
    registry["get_open_dialogs"] = {"handler": get_open_dialogs, "main_thread": False, "description": "List iClone's open modal dialogs (title, text, buttons). Works while a dialog blocks every other tool: call it when a tool hangs.", "inputSchema": {"type": "object", "properties": {}}}
    registry["answer_dialog"] = {"handler": answer_dialog, "main_thread": False, "description": "Press a button of an open iClone dialog by its label. Cancel/No/Close need no confirm; any other button (OK, Yes, Bake...) needs confirm='%s' and the user's yes. The tool that opened the dialog then returns." % _CONFIRM, "inputSchema": {"type": "object", "properties": {"button": {"type": "string", "description": "Button label, case-insensitive, without '&'"}, "dialog_id": {"type": "string", "description": "From get_open_dialogs; default the topmost dialog"}, "text_contains": {"type": "string", "description": "Pick the dialog whose title or text contains this (case-insensitive)"}, "confirm": {"type": "string", "enum": [_CONFIRM]}, "timeout_s": {"type": "number"}}, "required": ["button"]}}
