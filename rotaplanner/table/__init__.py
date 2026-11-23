import asyncio

from fastapi import APIRouter
from pydantic import BaseModel
from rotaplanner.database import database_connection
from . import queries
from .types import (
    Activity,
    Location,
    Role,
    Staff,
    StaffAssignment,
    UpdateLocationTable,
    UpdateStaffTable,
    UpdateAssignmentTable,
)

router = APIRouter(prefix="/table", tags=["API"])

"""
Expected shape of data:

export interface Location {
  id: string;
  name: string;
}
export interface Staff {
  id: string;
  name: string;
}
export interface Activity {
  id: string;
  name: string;
  activity_start: string;
  activity_finish: string;
  location_id: string;
  status: string;
  render_type: "location" | "staff";
  roles: { name: string }[];
  assignments: { id: string; staff: Staff }[];
}

interface ServerData {
  locations: Location[];
  staff: Staff[];
  activities: Record<string, Activity>;
}
"""


class TableData(BaseModel):
    locations: list[Location]
    staff: list[Staff]
    activities: dict[str, Activity]


@router.get("/getTableData")
async def get_table_data() -> TableData:
    # Fetch data from your database or any other source
    with database_connection() as db:
        locations = queries.locations(db)
        staff = queries.staff(db)
        activities = queries.activities(db)

    return TableData(
        locations=locations,
        staff=staff,
        activities=activities,
    )


class UpdateLocationResponse(BaseModel):
    success: bool


@router.post("/updateLocation")
async def update_location(payload: UpdateLocationTable) -> UpdateLocationResponse:
    with database_connection() as db:
        success = queries.update_location(payload, db)
        return UpdateLocationResponse(success=success)


class UpdateStaffResponse(BaseModel):
    success: bool


class UpdateActivityResponse(BaseModel):
    success: bool


@router.post("/updateStaff")
async def update_staff(payload: UpdateStaffTable) -> UpdateStaffResponse:
    with database_connection() as db:
        success = queries.update_staff(payload, db)
        return UpdateStaffResponse(success=success)


class UpdateAssignmentResponse(BaseModel):
    success: bool


@router.post("/updateAssignment")
async def update_assignment(payload: UpdateAssignmentTable) -> UpdateAssignmentResponse:
    with database_connection() as db:
        success = queries.update_assignment(payload, db)
        return UpdateAssignmentResponse(success=success)


@router.get("/getActivity/{activity_id}")
async def get_activity(activity_id: str) -> Activity | None:
    with database_connection() as db:
        activity = queries.activities(db, activity_id=activity_id).get(activity_id)
        return activity


@router.post("/updateActivity")
async def update_activity(payload: Activity) -> UpdateActivityResponse:
    with database_connection() as db:
        success = queries.update_activity(payload, db)
        return UpdateActivityResponse(success=success)
