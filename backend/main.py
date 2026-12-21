import os

import uvicorn
from fastapi import FastAPI

from app.services.event_store import EventStore
from app.routes.events import router as events_router
from app.routes.chargers import router as chargers_router
from app.routes.sessions import router as sessions_router

def create_app() -> FastAPI:
    app = FastAPI(
        title="Charger Monitoring Service",
        description="EV charger monitoring and session energy API",
        version="1.0.0"
    )

    app.state.event_store = EventStore()

    app.include_router(events_router)

    app.include_router(chargers_router)

    app.include_router(sessions_router)

    @app.get("/health")
    def health_check():
        return {"status": "ok"}

    return app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
    )
