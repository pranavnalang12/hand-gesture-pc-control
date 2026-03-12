from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from models import User, db, log_event
from routes.forms import LoginForm, RegisterForm


auth_bp = Blueprint('auth', __name__, url_prefix='/auth')
ADMIN_EMAILS = {"nalangpranav30@gmail.com", "khushi@gmail.com"}


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))

    form = RegisterForm()
    if form.validate_on_submit():
        username = form.username.data.strip()
        email = form.email.data.strip().lower()

        username_taken = User.query.filter_by(username=username).first()
        email_taken = User.query.filter_by(email=email).first()

        if username_taken:
            flash('Username is already in use.', 'danger')
            return render_template('auth/register.html', form=form)

        if email_taken:
            flash('Email is already registered.', 'danger')
            return render_template('auth/register.html', form=form)

        role = 'admin' if email in ADMIN_EMAILS else 'user'
        user = User(username=username, email=email, role=role)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        log_event('REGISTER', f'New user registered: {user.email}', actor=user)
        if role == 'admin':
            flash('Admin account created.', 'info')
        flash('Account created successfully. Please sign in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html', form=form)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()

        if not user or not user.check_password(form.password.data):
            flash('Invalid email or password.', 'danger')
            return render_template('auth/login.html', form=form)

        expected_role = 'admin' if user.email in ADMIN_EMAILS else 'user'
        if user.role != expected_role:
            user.role = expected_role
            db.session.commit()

        login_user(user, remember=form.remember.data)
        log_event('LOGIN', f'User signed in: {user.email}', actor=user)

        next_page = request.args.get('next')
        flash('Welcome back.', 'success')
        return redirect(next_page or url_for('main.dashboard'))

    return render_template('auth/login.html', form=form)


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    log_event('LOGOUT', f'User signed out: {current_user.email}', actor=current_user)
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('main.index'))
