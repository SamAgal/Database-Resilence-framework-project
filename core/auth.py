from functools import wraps
from flask import session, redirect, url_for, jsonify, request
from config.settings import Config

class AuthManager:
    @staticmethod
    def authenticate(username, password):
        user = Config.USERS.get(username)
        if user and user['password'] == password:
            session['user'] = username
            session['role'] = user['role']
            session['clearance'] = user['clearance']
            return True
        return False

    @staticmethod
    def logout():
        session.clear()

    @staticmethod
    def login_required(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user' not in session:
                if request.path.startswith('/api/'):
                    return jsonify({'error': 'Unauthorized access'}), 401
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated

