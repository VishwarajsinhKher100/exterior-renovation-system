from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.db.session import Base, SessionLocal, engine
from app.models import project as _project_model, region as _region_model  # noqa: F401
from app.models import material as _material_model  # noqa: F401
from app.models import assignment as _assignment_model  # noqa: F401
from app.models import redesign as _redesign_model  # noqa: F401
from app.models import measurement as _measurement_model  # noqa: F401
from app.models import estimate as _estimate_model  # noqa: F401
from app.routes.assignments import router as assignments_router
from app.routes.estimation import router as estimation_router
from app.routes.measurements import router as measurements_router
from app.routes.projects import router as projects_router
from app.routes.quantities import router as quantities_router
from app.routes.regions import router as regions_router
from app.routes.materials import router as materials_router
from app.routes.redesign import router as redesign_router
from app.services.material_seed import seed_materials
from app.routes import report


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_materials(db)
    yield


app = FastAPI(
    title="Backend API",
    version="0.1.0",
    lifespan=lifespan,
)

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

settings.uploads_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.uploads_dir)), name="uploads")
settings.generated_dir.mkdir(parents=True, exist_ok=True)
app.mount(
    "/generated",
    StaticFiles(directory=str(settings.generated_dir)),
    name="generated",
)
app.include_router(projects_router)
app.include_router(regions_router)
app.include_router(materials_router)
app.include_router(assignments_router)
app.include_router(redesign_router)
app.include_router(measurements_router)
app.include_router(quantities_router)
app.include_router(estimation_router)
app.include_router(report.router)

@app.get("/")
def root():
    return {"status": "ok", "message": "FastAPI backend is running"}
