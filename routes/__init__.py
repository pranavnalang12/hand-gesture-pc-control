from flask import Blueprint

from routes.auth import auth_bp
from routes.main import main_bp
from routes.profile import profile_bp
from routes.admin import admin_bp

__all__ = ['auth_bp', 'main_bp', 'profile_bp', 'admin_bp']
