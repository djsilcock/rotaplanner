# This module contains iterators for generating date ranges and recurring dates based on recurrence rules.

from datetime import datetime, timedelta
import sqlite3
from typing import Callable, Collection, Generator, Protocol
from dataclasses import dataclass, field

from rotaplanner.table.types import Activity
from rotaplanner.database import database_connection
from rotaplanner.table.queries import activities

def date_range(start: datetime, end: datetime, step: timedelta):
    current = start
    while current < end:
        yield current
        current += step

def day_in_week_filter(date: datetime, weekday: tuple[int]) -> bool:
    """Check if the date falls on one of the specified weekdays.
    @param date: The date to check.
    @param weekday: A tuple of integers representing the weekdays (0=Monday, 6=Sunday).
    @return: True if the date falls on one of the specified weekdays, False otherwise.
    """
    return date.weekday() in weekday

def week_in_month_filter(date: datetime, week: tuple[int]) -> bool:
    """Check if the date falls in one of the specified weeks of the month.
    @param date: The date to check.
    @param week: A tuple of integers representing the weeks of the month (0=first week, 3=fourth week, -1=last week).
    @return: True if the date falls in one of the specified weeks, False otherwise.
    """
    week_of_month = (date.day - 1) // 7
    days_in_month = 32-(date.replace(day=28) + timedelta(days=4)).day
    reverse_week_of_month = -((days_in_month - date.day) // 7)
    return week_of_month in week or reverse_week_of_month in week

def week_in_cycle_filter(date: datetime, epoch_date:datetime,week: tuple[int], cycle_length: int) -> bool:
    """Check if the date falls in one of the specified weeks of the cycle.
    @param date: The date to check.
    @param epoch_date: The reference start date of the cycle.
    @param week: A tuple of integers representing the weeks in the cycle (0=first week, cycle_length-1=last week).
    @param cycle_length: The length of the cycle in weeks.
    @return: True if the date falls in one of the specified weeks, False otherwise.
    """
    weeks_since_epoch = ((date - epoch_date).days // 7) % cycle_length
    return weeks_since_epoch in week

def month_in_year_filter(date: datetime, month: tuple[int]) -> bool:
    return date.month in month

def month_in_cycle_filter(date: datetime, epoch_date: datetime, month: tuple[int], cycle_length: int) -> bool:
    months_since_epoch = ((date.year - epoch_date.year) * 12 + (date.month - epoch_date.month)) % cycle_length
    return months_since_epoch in month

class FilterProtocol(Protocol):
    def __call__(self, date: datetime, **kwargs) -> bool:
        ...

@dataclass
class Offer:
    offer_set_id: str
    offer_id: int
    anchor_date: datetime
    start_date: datetime
    end_date: datetime
    activity_filter: Callable[[Activity], bool]
    matching_activities: list[Activity] = field(default_factory=list)

@dataclass
class OfferTemplateItem:
    start_date: timedelta
    end_date: timedelta
    activity_filter: Callable[[Activity], bool]
    def materialize(self, reference_date: datetime,offer_set_id:str,index:int) -> Offer:
        return Offer(
            offer_set_id=offer_set_id,
            offer_id=index,
            anchor_date=reference_date,
            start_date=reference_date + self.start_date,
            end_date=reference_date + self.end_date,
            activity_filter=self.activity_filter
        )


@dataclass
class OfferTemplateSet:
    offerset_id: str
    offer_template_items: list[OfferTemplateItem]
    anchor_date_filter: list[tuple[FilterProtocol,dict]]
    def materialize(self, reference_date: datetime) -> OfferSet:
        return OfferSet(
            offerset_id=self.offerset_id,
            offer_items=[item.materialize(reference_date,self.offerset_id,index) for index,item in enumerate(self.offer_template_items)],
            anchor_date=reference_date
        )
    
@dataclass
class OfferSet:
    offerset_id: str
    anchor_date: datetime
    offer_items: list[Offer]
    
    
def materialize_offer_sets(offer_sets: dict[str, OfferTemplateSet], start_date: datetime, end_date: datetime) -> dict[str, OfferSet]:
    materialized_offer_sets = {}
    for anchor_date in date_range(start_date, end_date, timedelta(days=1)):
        for offerset_id, offer_template_set in offer_sets.items():
            if not all(filter_func(date=anchor_date, **kwargs) for filter_func, kwargs in offer_template_set.anchor_date_filter):
                continue
            materialized_offer_sets[offerset_id, anchor_date] = offer_template_set.materialize(anchor_date)
    return materialized_offer_sets


def flatten_offer_sets(offer_sets: Collection[OfferSet]) -> list[Offer]:
    flattened_offers = {}
    for offer_set in offer_sets:
        flattened_offers.update({(offer_set.offerset_id, offer_set.anchor_date, offer.offer_id): offer for offer in offer_set.offer_items})
    return flattened_offers

def populate_matching_activities_optimized(conn: sqlite3.Connection, offer_sets: Collection[OfferSet]) -> None:
    """
    Populates matching activities for an OfferSet using a temporary table 
    and a single set-based JOIN query.
    Mutates the offer_sets in-place by populating their matching_activities lists.
    """
    cursor = conn.cursor()

    # 1. Create a temporary table to hold the offers
    cursor.execute("""
        CREATE TEMP TABLE temp_offers (
            id INTEGER PRIMARY KEY,
            start_time TIMESTAMP NOT NULL,
            finish_time TIMESTAMP NOT NULL
        )
    """)

    # 2. Bulk insert the offers using their index for tracking
    flattened_offers = flatten_offer_sets(offer_sets)
    offer_data = [
        (offer.start_time.isoformat(), offer.finish_time.isoformat())
        for offer in flattened_offers.values()
    ]
    cursor.executemany(
        "INSERT INTO temp_offers (start_time, finish_time) VALUES (?, ?)",
        offer_data
    )

    # 3. Perform a single JOIN query to fetch all potential candidate activities
    # Using an index-friendly range join
    query = """
        SELECT 
            o.start_time AS offer_start_time,
            o.finish_time AS offer_finish_time,
            a.id AS activity_id

        FROM temp_offers o
        JOIN activities a ON a.start >= o.start_time AND a.finish <= o.finish_time
        JOIN activity_tags_assoc ata ON ata.activity_id = a.id
        JOIN activity_tags at ON ata.tag_id = at.id
    """
    
    cursor.execute(query)
    rows = cursor.fetchall()
    offer_candidates = defaultdict(set)
    activities_store = {}
    for start,finish, activity_id in rows:
        offer_candidates[(start, finish)].add(activity_id)
        activities_store[activity_id] = None
    activities_store.update(activities(conn, activity_ids=activities_store.keys()))

    for offer_set in offer_sets:
        for offer in offer_set:
            activity_ids = offer_candidates[(offer.start_time, offer.finish_time)]
            for activity_id in activity_ids:
                activity = activities_store[activity_id]
                if offer.activity_filter(activity):
                    offer.matching_activities.append(activity)
    # 5. Clean up the temporary table
    
    conn.rollback()

def get_activities_from_offers(offersets: dict[tuple[str, datetime], OfferSet]) -> Generator[Activity, None, None]:
    with database_connection() as conn:
        intervals = [(offer.start_date, offer.end_date) for offer_set in offersets.values() for offer in offer_set.offer_items]
        activities_for_interval = get_activities_from_offer_intervals(conn, intervals)
        conn.execute("CREATE TEMP TABLE IF NOT EXISTS activity_offers (id INTEGER PRIMARY KEY, offerset_id TEXT, anchor_date TIMESTAMP, index_in_offerset INTEGER, start_date TIMESTAMP, end_date TIMESTAMP)")
        for ((offerset_id, anchor_date), offer_set) in offersets.items():
            for idx, offer in enumerate(offer_set.offer_items):
                conn.execute(
                    "INSERT INTO activity_offers (offerset_id, anchor_date, index_in_offerset, start_date, end_date) VALUES (?, ?, ?, datetime(?), datetime(?))",
                    (offerset_id, anchor_date, idx, offer.start_date, offer.end_date)
                )
        query = conn.execute("""SELECT activity_offers.offerset_id, activity_offers.anchor_date, activity_offers.index_in_offerset, activities.id, activity_tags_assocs.tag_id FROM activity_offers 
            JOIN activities ON activity_offers.start_date <= activities.start_date 
            AND activity_offers.end_date >=datetime(activities.start, '+' || activities.duration || ' minutes')
            JOIN activity_tags_assocs ON activities.id = activity_tags_assocs.activity_id
            """)
        activities_for_offer = {}
        activity_tags_for_activity = {}
        for row in query:
            offerset_id, anchor_date, index_in_offerset, activity_id, tag_id = row
            offer_id = (offerset_id, anchor_date, index_in_offerset)
            activities_for_offer.setdefault(offer_id, set()).add(activity_id)
            activity_tags_for_activity.setdefault(activity_id, set()).add(tag_id)
        activities_for_offer = {offer_id: }

def get_activities_from_offer(offer: Offer) -> Generator[Activity, None, None]:
    for activity in get_all_activities():
        if offer.activity_filter(activity):
            yield activity
