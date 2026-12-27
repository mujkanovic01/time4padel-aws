"""AWS Lambda entry (Mangum + FastAPI gateway proxy)."""

from mangum import Mangum

from app.main import app

handler = Mangum(app, lifespan="off")
