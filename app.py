from fastapi import FastAPI

from rotaplanner import table

app = FastAPI(root_path="/api", title="RotaPlanner API", version="0.1.0")

app.include_router(table.router)
