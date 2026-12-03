from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import actions, agent, documents, functions, health, objects
from app.db import graph, postgres
from app.errors import register_error_handlers


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await postgres.close()
    await graph.close()


app = FastAPI(title="SoleGraph Ontology API", version="0.1.0", lifespan=lifespan)
register_error_handlers(app)
app.include_router(health.router)
app.include_router(objects.router)
app.include_router(functions.router)
app.include_router(actions.router)
app.include_router(documents.router)
app.include_router(agent.router)
