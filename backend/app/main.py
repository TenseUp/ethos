from typing import Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.search import router as search_router

app = FastAPI(title="Ethos", description="Trust-weighted cross-marketplace product comparison")

# The extension calls this from a chrome-extension:// origin, not a normal
# web origin — restrict to that scheme rather than opening this up broadly.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"chrome-extension://.*",
    allow_methods=["POST"],
    allow_headers=["*"],
)

app.include_router(search_router, prefix="/api")


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}
