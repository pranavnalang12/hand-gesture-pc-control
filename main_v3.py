
"""
Project launcher.
Default: runs Flask frontend/backend on localhost:5000.
Optional: run gesture system with `python main_v3.py --gesture`.
"""
import argparse


def run_web():
    from app import app as flask_app
    flask_app.run(host="127.0.0.1", port=5000, debug=True)


def run_gesture():
    from gesture_v3.core.system import SystemController
    gesture_app = SystemController()
    gesture_app.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gesture", action="store_true", help="Run gesture control instead of Flask web app.")
    args = parser.parse_args()

    if args.gesture:
        run_gesture()
    else:
        run_web()
