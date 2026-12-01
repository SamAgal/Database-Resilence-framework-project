import os

class Config:
    SECRET_KEY = os.environ.get('AERIS_SECRET', 'netrunner-blackwall-9942-key')
    DB_HOST = os.environ.get('DB_HOST', 'localhost')
    DB_USER = os.environ.get('DB_USER', 'aeris')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', 'aeris123')
    DB_NAME = os.environ.get('DB_NAME', 'aeris_resilience_db')
    
    USERS = {
        'admin': {'password': 'password', 'role': 'DBA_ROOT', 'clearance': 'BLACKWALL_LVL_5'},
        'alt': {'password': 'ghost', 'role': 'NETRUNNER_ARCHITECT', 'clearance': 'SOULKILLER_OVERRIDE'},
        'reviewer': {'password': 'review2026', 'role': 'FACULTY_AUDITOR', 'clearance': 'READ_AUDIT'}
    }
