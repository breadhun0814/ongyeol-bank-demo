import os

from .app import create_app

app = create_app(local_demo=os.environ.get("BANK_LOCAL_DEMO") == "1")
