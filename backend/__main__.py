import os
import uvicorn

from .app import create_app

if __name__ == "__main__":
    uvicorn.run(create_app(local_demo=True), host="127.0.0.1",
                port=int(os.environ.get("PORT", "4173")), proxy_headers=False)
