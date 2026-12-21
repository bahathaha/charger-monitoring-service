import os

import uvicorn
from fastapi import FastAPI

app = FastAPI(
    title="Charger Monitoring Service",
    description="EV charger monitoring and session energy API",
    version="1.0.0"
)

@app.get("/health")
def health_check():
    return {"status": "ok"}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
    )