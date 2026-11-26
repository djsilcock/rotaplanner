from pydantic import BaseModel, Field, computed_field
import datetime
from typing import Literal
import strawberry


@strawberry.pydantic.type
class Location(BaseModel):
    id: str | None
    name: str


@strawberry.pydantic.type
class StaffSkill(BaseModel):
    id: str
    name: str


@strawberry.pydantic.type
class Staff(BaseModel):
    id: str | None
    name: str
    skills: list[StaffSkill] = Field(default_factory=list)


@strawberry.pydantic.type
class Role(BaseModel):
    id: int
    name: str


@strawberry.pydantic.type
class StaffAssignment(BaseModel):
    id: int | None = None
    staff_id: str
    availability_type: str = "available"
    attendance: int = 100
    flags: list[str] = Field(default_factory=list)
    role: Role | None = None
    clash: bool = False
    side_quest: list[StaffAssignment] = Field(default_factory=list)


@strawberry.pydantic.type
class Activity(BaseModel):
    id: str
    name: str
    location_id: str | None

    @computed_field
    @property
    def status(self) -> str:
        return "ok" if len(self.assignments) > 0 else "unfilled"

    render_type: str = ""
    cell: tuple[str, str] = ()
    activity_start: datetime.datetime
    activity_finish: datetime.datetime
    assignments: list[StaffAssignment] = Field(default_factory=list)
    roles: list[Role] = Field(default_factory=list)
    tags: set[str] = Field(default_factory=set)


class UpdateLocationTable(BaseModel):
    location_id: str | None
    activity_id: str
    start_date: datetime.date
    suggested_activity_id: str | None = None
    drop_effect: Literal["move", "copy"]


class UpdateStaffTable(BaseModel):
    staff_id: str | None
    activity_id: str
    original_staff_id: str | None = None
    drop_effect: Literal["move", "copy"]


class UpdateAssignmentTable(BaseModel):
    assignment_id: int | None
    activity_id: str
    drop_effect: Literal["move", "copy"]
