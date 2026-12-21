import os

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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

    frontend_port = int(os.environ.get("FRONTEND_PORT", 3000))
    # Browsers omit the default HTTP port from the Origin header.
    port_suffix = "" if frontend_port == 80 else f":{frontend_port}"
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://localhost{port_suffix}",
            f"http://127.0.0.1{port_suffix}",
        ],
        allow_methods=["GET"],
        allow_credentials=False,
    )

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
