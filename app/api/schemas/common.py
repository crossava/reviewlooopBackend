from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class ReadModel(BaseModel):
    """База для ответов: строится из объектов сервисного слоя по атрибутам."""

    model_config = ConfigDict(from_attributes=True)
