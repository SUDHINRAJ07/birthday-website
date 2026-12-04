import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'surpriselink-super-secret-key-2026')
    
    # Database Configuration:
    # Uses PostgreSQL / MySQL URL from environment on Render,
    # with an automated fallback to sqlite:///surpriselink.db for offline development.
    db_url = os.environ.get('DATABASE_URL') or os.environ.get('MYSQL_URL')
    if db_url:
        db_url = db_url.strip().strip('"').strip("'")
        if db_url.startswith('mysql://'):
            db_url = db_url.replace('mysql://', 'mysql+pymysql://', 1)
        elif db_url.startswith('postgres://'):
            db_url = db_url.replace('postgres://', 'postgresql+psycopg2://', 1)
        elif db_url.startswith('postgresql://'):
            db_url = db_url.replace('postgresql://', 'postgresql+psycopg2://', 1)
    
    SQLALCHEMY_DATABASE_URI = db_url or f"sqlite:///{os.path.join(BASE_DIR, 'surpriselink.db')}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Image & Audio Uploads
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB max total upload limit
    MAX_AUDIO_BYTES = 12 * 1024 * 1024     # 12 MB max custom song limit
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
    ALLOWED_AUDIO_EXTENSIONS = {'mp3', 'mpeg', 'wav', 'ogg', 'm4a', 'aac', 'webm', 'mp4'}
