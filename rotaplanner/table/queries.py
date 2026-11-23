import sqlite3
from collections.abc import Collection
from logging import getLogger

from .types import (
    Activity,
    Location,
    Role,
    Staff,
    StaffAssignment,
    StaffSkill,
    UpdateAssignmentTable,
    UpdateLocationTable,
    UpdateStaffTable,
)

import datetime

logger = getLogger(__name__)


__all__ = ["locations", "staff", "activities", "dates"]


def locations(db: sqlite3.Connection) -> list[Location]:
    logger.info("Loading locations from database")
    locations = [
        Location(id=row["id"], name=row["name"])
        for row in db.execute("SELECT id, name FROM locations").fetchall()
    ]
    return locations


def staff(db: sqlite3.Connection, select: Collection = None) -> list[Staff]:
    logger.info("Loading staff from database")
    staffdict = {}
    staff = []
    if select is not None:
        db.execute("""
        DROP TABLE IF EXISTS temp_staff_ids;
        CREATE TEMP TABLE temp_staff_ids (id TEXT);
        """)

        db.executemany(
            "INSERT INTO temp_staff_ids (id) VALUES (?)", [(sid,) for sid in select]
        )

        query_insertion = "FROM temp_staff_ids ts JOIN staff ON ts.id = staff.id"
    else:
        query_insertion = "FROM staff"

    query = f"""SELECT staff.id as sid, staff.name as sname, skills.id as skill_id, skills.name as skill_name
                {query_insertion}
                LEFT JOIN staff_skills ON staff.id = staff_skills.staff_id
                LEFT JOIN skills ON staff_skills.skill_id = skills.id
                """
    for row in db.execute(query).fetchall():
        if row["sid"] not in staffdict:
            staff_member = Staff(id=row["sid"], name=row["sname"])
            staffdict[row["sid"]] = staff_member
            staff.append(staff_member)
        staff_member = staffdict[row["sid"]]
        if staff_member and row["skill_id"] is not None:
            staff_member.skills.append(
                StaffSkill(id=row["skill_id"], name=row["skill_name"])
            )
    return staff


def activities(
    db: sqlite3.Connection, *, activity_ids: Collection[str] | None = None
) -> dict[str, Activity]:
    logger.info("Loading activities from database")
    activities: dict[str, Activity] = {}
    staffassignments: dict[str, StaffAssignment] = {}
    roles: dict[str, Role] = {}
    tags: dict[str, str] = {}
    if activity_ids is not None:
        activity_ids = list(activity_ids)
        temp_table_sql = """
        DROP TABLE IF EXISTS temp_activity_ids;
        CREATE TEMP TABLE temp_activity_ids (id TEXT);
        """
        db.execute(temp_table_sql)
        db.executemany(
            "INSERT INTO temp_activity_ids (id) VALUES (?)",
            [(aid,) for aid in activity_ids],
        )
        activity_filter = (
            "FROM temp_activity_ids tai JOIN activities ON activities.id = tai.id"
        )
    else:
        activity_filter = "FROM activities"

    activities_sqlquery = f"""
        WITH rsa1 AS (
        SELECT 
            sa.assignment_id,
            sa.staff_id,
            sa.activity_id,
            sa.attendance as attendance,
            sa.side_quest_of AS side_quest_of,
            act.start AS activity_start,
            act.duration AS activity_duration,
            datetime(act.start, '+' || act.duration || ' minutes') AS activity_finish

        FROM staff_assignments sa
        JOIN activities act ON sa.activity_id = act.id

        ),
        rich_staff_assignments as (
        SELECT 
            assignment_id,
            staff_id,
            activity_id,
            attendance,
            side_quest_of,
            activity_start,
            activity_finish,
            (
                SELECT COALESCE(SUM(a2.attendance), 0)
                FROM rsa1 a2 
                WHERE a.activity_finish >= a2.activity_start 
                AND a.activity_start <= a2.activity_finish 
				AND a.staff_id = a2.staff_id
            ) AS clash
        FROM rsa1 a
                )


        SELECT 
            activities.id, 
            activities.name, 
            location_id,
            activities.start, 
            datetime(activities.start, '+' || activities.duration || ' minutes') AS activities_finish,
            activity_tag_assocs.tag_id,
            activity_roles.id,
            activity_roles.name as role_name,
            staff_assignments.assignment_id, 
            staff_assignments.staff_id,
			rich_staff_assignments.clash as clash
            
        {activity_filter}
        
        LEFT JOIN staff_assignments on activities.id = staff_assignments.activity_id
        LEFT JOIN activity_roles ON activity_roles.id = staff_assignments.role_id  
        LEFT JOIN activity_tag_assocs ON activities.id = activity_tag_assocs.activity_id
		LEFT JOIN rich_staff_assignments ON rich_staff_assignments.assignment_id = staff_assignments.assignment_id"""

    for row in db.execute(activities_sqlquery, ()).fetchall():
        try:

            (
                activities_id,
                activities_name,
                locations_id,
                activities_start,
                activities_finish,
                activity_tags_id,
                role_id,
                role_name,
                staffassignments_id,
                staffassignments_staff_id,
                clash,
            ) = row
            print(row)
            if activities_id not in activities:
                activities[activities_id] = Activity(
                    id=activities_id,
                    name=activities_name,
                    location_id=locations_id,
                    activity_start=activities_start,
                    activity_finish=activities_finish,
                )
            activity = activities[activities_id]
            if role_id is not None:
                if role_id not in roles:
                    roles[role_id] = Role(id=role_id, name=role_name)
                    activity.roles.append(roles[role_id])
                role = roles[role_id]
            else:
                role = None
            if activity_tags_id is not None:
                activity.tags.add(activity_tags_id)
            if staffassignments_id is not None:
                if staffassignments_id not in staffassignments:
                    staffassignments[staffassignments_id] = StaffAssignment(
                        id=staffassignments_id,
                        staff_id=staffassignments_staff_id,
                        flags=[],
                        role=role,
                        clash=clash > 100,
                    )
                activity.assignments.append(staffassignments[staffassignments_id])
        except Exception as e:
            logger.error(f"Error processing row {tuple(row)}: {e}")
            raise e
    return activities


def update_location(payload: UpdateLocationTable, db: sqlite3.Connection) -> bool:

    try:
        with db:
            activity_id = payload.activity_id
            if payload.drop_effect == "copy":

                # 1. Fetch existing row
                row = db.execute(
                    "SELECT * FROM activities WHERE id = ?", (activity_id,)
                ).fetchone()

                if row:
                    # 2. Convert row to dict and remove the Primary Key
                    data = dict(row)
                    data["id"] = payload.suggested_activity_id

                    # 3. Construct dynamic INSERT query
                    columns = ", ".join(data.keys())
                    placeholders = ", ".join(["?"] * len(data))
                    query = (
                        f"INSERT INTO activities ({columns}) VALUES ({placeholders})"
                    )

                    # 4. Execute insert and commit
                    db.execute(query, list(data.values()))

                    print(
                        f"Duplicated row {activity_id} -> New Row ID: {payload.suggested_activity_id}"
                    )
                    activity_id = payload.suggested_activity_id

            activity_query = (
                """SELECT start, location_id FROM activities WHERE id = :id"""
            )
            activity_row = db.execute(activity_query, {"id": activity_id}).fetchone()
            if activity_row is None:
                raise ValueError(f"activity with id {activity_id} not found")

            update_sqlquery = """UPDATE activities SET location_id = :location_id, start=DATETIME(date(:new_date)||' '||time(start)) WHERE id = :id"""
            db.execute(
                update_sqlquery,
                {
                    "new_date": payload.start_date,
                    "location_id": payload.location_id,
                    "id": activity_id,
                },
            )

    except sqlite3.IntegrityError as e:
        logger.error("Integrity error:", e)
        return False
    except ValueError as e:
        logger.error("Value error:", e)
        return False
    return True


def update_staff(payload: UpdateStaffTable, db: sqlite3.Connection) -> bool:
    try:
        # sense check
        if payload.activity_id is None:
            raise ValueError("activity_id cannot be None")
        if payload.original_staff_id is None and payload.staff_id is None:
            raise ValueError("Either original_staff_id or staff_id must be provided")
        if payload.original_staff_id == payload.staff_id:
            return True
        with db:
            activity_id = payload.activity_id
            original_staff_id = payload.original_staff_id
            if original_staff_id is None:
                insert_query = """INSERT INTO staff_assignments (activity_id, staff_id) VALUES (:activity_id, :staff_id)"""
                db.execute(
                    insert_query,
                    {
                        "activity_id": activity_id,
                        "staff_id": payload.staff_id,
                    },
                )
            elif payload.staff_id is None:
                delete_query = """DELETE FROM staff_assignments WHERE activity_id = :activity_id AND staff_id = :original_staff_id"""
                db.execute(
                    delete_query,
                    {
                        "activity_id": activity_id,
                        "original_staff_id": original_staff_id,
                    },
                )
            elif payload.drop_effect == "copy":
                row = db.execute(
                    "SELECT * FROM staff_assignments WHERE activity_id = ? AND staff_id = ?",
                    (activity_id, payload.original_staff_id),
                ).fetchone()

                if row:
                    # 2. Convert row to dict and remove the Primary Key
                    data = dict(row)
                    del data["assignment_id"]
                    data["staff_id"] = payload.staff_id

                    # 3. Construct dynamic INSERT query
                    columns = ", ".join(data.keys())
                    placeholders = ", ".join(["?"] * len(data))
                    query = f"INSERT INTO staff_assignments ({columns}) VALUES ({placeholders})"

                    # 4. Execute insert and commit
                    db.execute(query, list(data.values()))

                    print(
                        f"Duplicated staff assignment {activity_id} -> New Staff ID: {payload.staff_id}"
                    )
            elif payload.drop_effect == "move":

                update_sqlquery = """UPDATE staff_assignments SET staff_id = :staff_id WHERE activity_id = :activity_id AND staff_id = :original_staff_id"""
                db.execute(
                    update_sqlquery,
                    {
                        "staff_id": payload.staff_id,
                        "activity_id": activity_id,
                        "original_staff_id": payload.original_staff_id,
                    },
                )
    except sqlite3.IntegrityError as e:
        logger.error("Integrity error:", e)
        return False
    except ValueError as e:
        logger.error("Value error:", e)
        return False
    return True


def update_assignment(payload: UpdateAssignmentTable, db: sqlite3.Connection) -> bool:
    try:
        with db:
            assignment_id = payload.assignment_id
            if payload.drop_effect == "copy":
                row = db.execute(
                    "SELECT * FROM staff_assignments WHERE assignment_id = ?",
                    (assignment_id,),
                ).fetchone()

                if row:
                    data = dict(row)
                    del data["assignment_id"]
                    data["activity_id"] = payload.activity_id
                    columns = ", ".join(data.keys())
                    placeholders = ", ".join(["?"] * len(data))
                    query = f"INSERT INTO staff_assignments ({columns}) VALUES ({placeholders})"

                    db.execute(query, list(data.values()))
            elif payload.drop_effect == "move":
                update_sqlquery = """UPDATE staff_assignments SET activity_id = :activity_id WHERE assignment_id = :assignment_id"""
                db.execute(
                    update_sqlquery,
                    {
                        "activity_id": payload.activity_id,
                        "assignment_id": assignment_id,
                    },
                )
    except sqlite3.IntegrityError as e:
        logger.error("Integrity error:", e)
        return False
    except ValueError as e:
        logger.error("Value error:", e)
        return False
    return True

def partial_update_activity(db:sqlite3.Connection,)
def update_activity(payload: Activity, db: sqlite3.Connection) -> bool:
    try:
        with db:
            update_sqlquery = """
            UPDATE activities
            SET name = :name,
                start = :start,
                finish = :finish,
                location_id = :location_id
                
            WHERE id = :id
            """
            db.execute(
                update_sqlquery,
                {
                    "name": payload.name,
                    "start": payload.activity_start,
                    "finish": payload.activity_finish,
                    "location_id": payload.location.id if payload.location else None,
                    "id": payload.id,
                },
            )
            existing_assignments = db.execute(
                "SELECT * FROM staff_assignments WHERE activity_id = ?",
                (payload.id,),
            ).fetchall()
            existing_assignment_ids = {
                assignment["assignment_id"] for assignment in existing_assignments
            }
            NEW_ASSIGNMENT_ID = -1
            payload_assignment_ids = {
                a.id for a in payload.assignments if a.id != NEW_ASSIGNMENT_ID
            }
            illegal_assignment_ids = payload_assignment_ids - existing_assignment_ids
            assignments_to_add = [
                a for a in payload.assignments if a.id == NEW_ASSIGNMENT_ID
            ]
            assignment_ids_to_remove = existing_assignment_ids - payload_assignment_ids
            if illegal_assignment_ids:
                logger.error(
                    f"Illegal assignment IDs detected: {illegal_assignment_ids}"
                )
                # abort the transaction due to illegal assignment IDs
                return False

            # check that payload assignments match existing assignments or are new and delete any removed assignments

            db.executemany(
                "INSERT INTO staff_assignments (activity_id, staff_id) VALUES (?, ?)",
                [
                    (payload.id, assignment.staff.id)
                    for assignment in assignments_to_add
                ],
            )

            if assignment_ids_to_remove:
                db.executemany(
                    "DELETE FROM staff_assignments WHERE assignment_id = ?",
                    [(assignment_id,) for assignment_id in assignment_ids_to_remove],
                )
    except sqlite3.IntegrityError as e:
        logger.error("Integrity error:", e)
        return False
    except ValueError as e:
        logger.error("Value error:", e)
        return False
    return True
