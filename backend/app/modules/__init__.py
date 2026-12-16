"""Phase modules. Each exposes an APIRouter under /api/v1."""
from app.modules import identity, intake, portfolio

ROUTERS = [identity.router, intake.router, portfolio.router]
