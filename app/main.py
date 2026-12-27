from contextlib import asynccontextmanager

from app.views.user import UserSchema
from fastapi import FastAPI

from app.utils.config import db_config
from app.utils.database import sessionmanager
from fastapi.middleware.cors import CORSMiddleware

from fastapi.params import Depends
import os


lifespan = None


sessionmanager.init(db_config.DB_CONFIG)

server = FastAPI(title="FastAPI server", lifespan=lifespan)
ALLOWED_HOSTS = ["*"]
server.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_HOSTS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.controllers.userController import router as user_router
from app.controllers.auth.nativeAuth import router as auth_router
from app.controllers.auth.googleAuth import router as google_auth_router
from app.controllers.squadController import router as squad_router
from app.controllers.algorithmController import router as algorithm_router
from app.controllers.playerController import router as player_router
from app.controllers.planController import router as plan_router
from app.controllers.miniLeagueController import router as mini_league_router
from app.controllers.xminsOverrideController import router as xmins_override_router
server.include_router(user_router, prefix="/api", tags=["user"])
server.include_router(auth_router, prefix="/api", tags=["auth"])
server.include_router(google_auth_router, prefix="/api", tags=["google"])
server.include_router(squad_router, prefix="/api", tags=["squad"])
server.include_router(algorithm_router, prefix="/api")
server.include_router(player_router, prefix="/api", tags=["player"])
server.include_router(plan_router, prefix="/api", tags=["plan"])
server.include_router(mini_league_router, prefix="/api", tags=["mini-league"])
server.include_router(xmins_override_router, prefix="/api")


