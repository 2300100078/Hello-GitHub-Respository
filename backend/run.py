import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import create_app
from app.extensions import db
from config import Config

app = create_app(Config)


if __name__ == "__main__":
    with app.app_context():
        if app.config.get("AUTO_CREATE_TABLES", True):
            db.create_all()
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=False)
