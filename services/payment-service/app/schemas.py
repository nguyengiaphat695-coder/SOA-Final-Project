from pydantic import BaseModel


class HealthView(BaseModel):
    status: str
    service: str
    database: str
