import subprocess
import sys
from pathlib import Path

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required


main_bp = Blueprint('main', __name__)
GESTURE_PROCESS = None


def _gesture_running():
    global GESTURE_PROCESS
    return GESTURE_PROCESS is not None and GESTURE_PROCESS.poll() is None


@main_bp.route('/')
def index():
    return render_template('landing.html')


@main_bp.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', user=current_user, gesture_running=_gesture_running())


@main_bp.route('/pc-control/start', methods=['POST'])
@login_required
def start_pc_control():
    global GESTURE_PROCESS
    if _gesture_running():
        flash('PC control is already running.', 'info')
        return redirect(url_for('main.dashboard'))

    project_root = Path(__file__).resolve().parents[1]
    command = [sys.executable, str(project_root / 'main_v3.py'), '--gesture']

    GESTURE_PROCESS = subprocess.Popen(
        command,
        cwd=str(project_root),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    flash('PC control started. Use your hand gestures now.', 'success')
    return redirect(url_for('main.dashboard'))


@main_bp.route('/pc-control/stop', methods=['POST'])
@login_required
def stop_pc_control():
    global GESTURE_PROCESS
    if not _gesture_running():
        flash('PC control is not running.', 'warning')
        return redirect(url_for('main.dashboard'))

    GESTURE_PROCESS.terminate()
    GESTURE_PROCESS = None
    flash('PC control stopped.', 'info')
    return redirect(url_for('main.dashboard'))
