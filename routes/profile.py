from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from models import User, db, log_event
from routes.forms import ProfileForm
from routes.auth import ADMIN_EMAILS


profile_bp = Blueprint('profile', __name__, url_prefix='/profile')


@profile_bp.route('/', methods=['GET', 'POST'])
@login_required
def manage_profile():
    form = ProfileForm(obj=current_user)

    if form.validate_on_submit():
        username = form.username.data.strip()
        email = form.email.data.strip().lower()
        bio = (form.bio.data or '').strip()

        username_owner = User.query.filter(User.username == username, User.id != current_user.id).first()
        email_owner = User.query.filter(User.email == email, User.id != current_user.id).first()

        if username_owner:
            flash('Username already taken by another account.', 'danger')
            return render_template('profile.html', form=form)

        if email_owner:
            flash('Email already taken by another account.', 'danger')
            return render_template('profile.html', form=form)

        if form.new_password.data:
            if not form.current_password.data:
                flash('Enter current password to set a new password.', 'warning')
                return render_template('profile.html', form=form)

            if not current_user.check_password(form.current_password.data):
                flash('Current password is incorrect.', 'danger')
                return render_template('profile.html', form=form)

            current_user.set_password(form.new_password.data)

        current_user.username = username
        current_user.email = email
        current_user.bio = bio
        current_user.role = 'admin' if email in ADMIN_EMAILS else 'user'

        db.session.commit()
        log_event('PROFILE_UPDATE', f'Profile updated: {current_user.email}', actor=current_user)
        flash('Profile updated successfully.', 'success')
        return redirect(url_for('profile.manage_profile'))

    return render_template('profile.html', form=form)
