"""Phase modules. Each exposes an APIRouter under /api/v1."""
from app.modules import decisions, identity, improvement, intake, investigation, integrations, leadership, portfolio, publication, workforce

ROUTERS = [identity.router, intake.router, portfolio.router, investigation.router, decisions.router, improvement.router, workforce.router, leadership.router, integrations.router, publication.router]
