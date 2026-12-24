"""Start the app:  python run.py"""
import threading
import webbrowser

from web.server import create_app

PORT = 5000

if __name__ == "__main__":
    address = f"http://127.0.0.1:{PORT}"
    print(f"Transit System is running at {address}  (press Ctrl+C to stop)")
    threading.Timer(1.0, webbrowser.open, args=[address]).start()
    create_app().run(port=PORT)
