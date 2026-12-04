from fastapi import Depends

from app.Authentication.dependencies import (
    AuthenticatedUser,
    get_authenticated_user,
)
from app.Health.Catalog.dao.health_catalog_repository import HealthCatalogRepository
from app.Health.Catalog.services.health_catalog_service import HealthCatalogService
from app.common.connections.db.supabase_client import (
    create_authenticated_supabase_client,
)


def get_health_catalog_service(
    authenticated_user: AuthenticatedUser = Depends(get_authenticated_user),
) -> HealthCatalogService:
    client = create_authenticated_supabase_client(
        authenticated_user.access_token
    )
    return HealthCatalogService(HealthCatalogRepository(client))
