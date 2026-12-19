"""The double-click version of the app, for someone who doesn't use Python or Terminal.

It runs the web app on this computer only, opens it in the browser, and shows a small window
for stopping it. PyInstaller turns this file into a Mac or Windows app (see desktop.spec).
The GL account map is kept in the user's home folder, so replacing the app never loses it.
"""

import os
import sys
import threading
import tkinter
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import messagebox

import waitress

from web_app import create_app

NAME = "GUASFCU Investment Rec"
PORT = 52741
URL = f"http://127.0.0.1:{PORT}/"
ACCOUNT_MAP = Path.home() / NAME / "gl_accounts.json"


def is_already_running():
    """True if a second double-click should just show the app that is already open."""
    try:
        with urllib.request.urlopen(URL, timeout=2) as page:
            return b"GUASFCU" in page.read()
    except OSError:
        return False


def start_server():
    """Run the web app in the background. 127.0.0.1 means no other computer can reach it."""
    os.environ["GL_CONFIG_PATH"] = str(ACCOUNT_MAP)
    os.environ["APP_PASSWORD"] = ""  # not needed, because only this computer can open the app
    app = create_app(is_desktop=True)
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1"]
    server = waitress.create_server(app, host="127.0.0.1", port=PORT)
    threading.Thread(target=server.run, daemon=True).start()


def show_window():
    """A small window that says the app is running. Closing it stops the app."""
    window = tkinter.Tk()
    window.title(NAME)
    window.resizable(False, False)
    tkinter.Label(window, text=f"{NAME} is running in your browser.", padx=32, pady=16).pack()
    tkinter.Button(window, text="Open in browser", command=lambda: webbrowser.open(URL)).pack()
    tkinter.Button(window, text="Quit", command=window.destroy).pack(pady=(8, 8))
    tkinter.Label(window, text="Keep this window open while you work.", padx=32).pack(pady=(0, 16))
    window.mainloop()


def main():
    """Start the app, or show the one that is already running."""
    if not is_already_running():
        try:
            start_server()
        except OSError:
            messagebox.showerror(NAME, "The app could not start. Restart your computer and try again.")
            sys.exit(1)
        webbrowser.open(URL)
        show_window()
    else:
        webbrowser.open(URL)


if __name__ == "__main__":
    main()
