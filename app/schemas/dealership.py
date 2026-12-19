from pydantic import BaseModel, ConfigDict


class DealershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    timezone: str


class ManagerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    dealership_id: int
