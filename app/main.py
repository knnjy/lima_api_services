import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.Authentication import router as authentication_router
from app.Chatbot.router.chat_router import router as chat_router
from app.IdentityAndAccess.router.profile_router import router as profile_router
from app.Farm.FarmManagement.router.farm_router import router as farm_crud_router
from app.Farm.FarmMemberships.router.farm_membership_router import (
    farm_memberships_router,
    router as farm_router,
)
from app.LivestockRegistry.router.animal_router import router as animal_router
from app.LivestockRegistry.router.animal_group_router import router as animal_group_router
from app.LivestockRegistry.router.species_router import router as species_router
from app.LivestockRegistry.router.weight_record_router import (
    router as weight_record_router,
)
from app.Farm.FarmInvitations.router.farm_invitation_router import (
    accept_router as farm_invitation_accept_router,
    router as farm_invitation_router,
)
from app.Farm.FarmSettings.router.farm_settings_router import (
    router as farm_settings_router,
)
from app.FeedAndInventory.FeedStock.router.feed__stock_router import (
    router as feed_stock_router,
)
from app.FeedAndInventory.FeedType.router.feed_type_router import (
    router as feed_type_router,
)
from app.Health.HealthReport.router.health_observation_router import (
    router as health_observation_router,
)
from app.Health.Catalog.router.health_catalog_router import (
    router as health_catalog_router,
)
from app.Health.Vaccination.router.vaccination_router import (
    router as vaccination_router,
)
from app.Health.Treatment.router.treatment_router import (
    router as treatment_router,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
frontend_url = os.getenv("FRONTEND_URL", "").strip()
if frontend_url:
    parsed_frontend_url = urlsplit(frontend_url)
    if (
        parsed_frontend_url.scheme not in ("http", "https")
        or not parsed_frontend_url.netloc
    ):
        raise RuntimeError("FRONTEND_URL must be an absolute HTTP(S) URL")
    frontend_origin = f"{parsed_frontend_url.scheme}://{parsed_frontend_url.netloc}"
else:
    frontend_origin = None

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[frontend_origin] if frontend_origin else [],
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Client-Info",
        "X-Client-Version",
    ],
)
app.include_router(authentication_router)
app.include_router(chat_router)
app.include_router(profile_router)
app.include_router(farm_crud_router)
app.include_router(farm_router)
app.include_router(farm_memberships_router)
app.include_router(animal_router)
app.include_router(animal_group_router)
app.include_router(species_router)
app.include_router(weight_record_router)
app.include_router(farm_invitation_router)
app.include_router(farm_invitation_accept_router)
app.include_router(farm_settings_router)
app.include_router(feed_stock_router)
app.include_router(feed_type_router)
app.include_router(health_observation_router)
app.include_router(health_catalog_router)
app.include_router(vaccination_router)
app.include_router(treatment_router)
