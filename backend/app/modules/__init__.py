"""Phase modules. Each exposes an APIRouter under /api/v1."""
from app.modules import identity, intake

ROUTERS = [identity.router, intake.router]
