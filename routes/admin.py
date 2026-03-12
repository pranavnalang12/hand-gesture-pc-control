from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models import SystemLog, User, db, log_event
from routes.auth import ADMIN_EMAILS


admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


def admin_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view_func(*args, **kwargs)

    return wrapped


@admin_bp.route('/')
@admin_required
def dashboard():
    users = User.query.order_by(User.created_at.desc()).all()
    logs = SystemLog.query.order_by(SystemLog.created_at.desc()).limit(100).all()
    return render_template('admin/dashboard.html', users=users, logs=logs)


@admin_bp.route('/promote/<int:user_id>', methods=['POST'])
@admin_required
def promote_user(user_id):
    user = User.query.get_or_404(user_id)

    if user.email not in ADMIN_EMAILS:
        flash('Only configured admin emails can have admin role.', 'danger')
        return redirect(url_for('admin.dashboard'))

    if user.role == 'admin':
        flash('User is already an admin.', 'info')
        return redirect(url_for('admin.dashboard'))

    user.role = 'admin'
    db.session.commit()
    log_event('PROMOTE_USER', f'Promoted {user.email} to admin.', actor=current_user)
    flash(f'{user.username} promoted to admin.', 'success')
    return redirect(url_for('admin.dashboard'))


@admin_bp.route('/delete/<int:user_id>', methods=['POST'])
@admin_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)

    if user.id == current_user.id:
        flash('You cannot delete your own account.', 'danger')
        return redirect(url_for('admin.dashboard'))

    email = user.email
    db.session.delete(user)
    db.session.commit()

    log_event('DELETE_USER', f'Deleted user {email}.', actor=current_user)
    flash('User deleted.', 'warning')
    return redirect(url_for('admin.dashboard'))
