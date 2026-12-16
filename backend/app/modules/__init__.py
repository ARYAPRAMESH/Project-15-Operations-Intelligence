"""Phase modules. Each exposes an APIRouter under /api/v1."""
from app.modules import decisions, identity, improvement, intake, investigation, portfolio

ROUTERS = [identity.router, intake.router, portfolio.router, investigation.router, decisions.router, improvement.router]
