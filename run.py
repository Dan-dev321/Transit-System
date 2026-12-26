"""Start the app:  python run.py"""
import socket
import sys
import threading
import webbrowser

from web.server import create_app

PORT = 5000


def is_running() -> bool:
    """True if something is already answering at our address."""
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex(("127.0.0.1", PORT)) == 0


if __name__ == "__main__":
    # Windows would happily start a second copy, and the browser could then reach the
    # old one, which still has the old code loaded.
    if is_running():
        sys.exit(f"The app (or another program) is already running on port {PORT}.\n"
                 "Go to the terminal it is running in and press Ctrl+C, then try again.")

    address = f"http://127.0.0.1:{PORT}"
    print(f"Transit System is running at {address}  (press Ctrl+C to stop)")
    threading.Timer(1.0, webbrowser.open, args=[address]).start()
    create_app().run(port=PORT)
