from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Base for responses: can be filled straight from a database row."""

    model_config = ConfigDict(from_attributes=True)


class Page[Item](BaseModel):
    items: list[Item]
    total: int
    page: int
    page_size: int
