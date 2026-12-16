"""Phase modules. Each exposes an APIRouter under /api/v1."""
from app.modules import identity

ROUTERS = [identity.router]
