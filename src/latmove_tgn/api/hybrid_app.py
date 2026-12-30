"""Standalone v3 service; historical result packages retain their validation."""
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from latmove_tgn.api.hybrid_routes import create_hybrid_router


def create_hybrid_app():
    app=FastAPI(title='STAR-TGN Hybrid Research API',version='3.0.0')
    origins=os.getenv('LATMOVE_TGN_DASHBOARD_ORIGINS','http://127.0.0.1:3013,http://localhost:3013').split(',')
    app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET'],allow_headers=['*'])
    app.include_router(create_hybrid_router(Path(os.getenv('STAR_TGN_RESULTS','artifacts/star-v3'))))

    @app.get('/health')
    def health():return {'status':'ok','service':'star-tgn-hybrid','training':'cloud only'}

    return app
