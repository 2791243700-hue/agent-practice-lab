from sqlalchemy import JSON, Column, ForeignKey, Integer, MetaData, String, Table, UniqueConstraint

metadata = MetaData()
records = Table(
    "records",
    metadata,
    Column("kind", String, primary_key=True),
    Column("id", String, primary_key=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("data", JSON, nullable=False),
)
events = Table(
    "events",
    metadata,
    Column("run_id", String, primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("owner_id", String, nullable=False),
    Column("data", JSON, nullable=False),
)

occurrences = Table(
    "schedule_occurrences",
    metadata,
    Column("id", String, primary_key=True),
    Column("owner_id", String, nullable=False),
    Column("attempt_id", String, nullable=False),
    Column("schedule_id", String, nullable=False),
    Column("scheduled_at_utc", String, nullable=False),
    Column("data", JSON, nullable=False),
    UniqueConstraint("attempt_id", "schedule_id", "scheduled_at_utc", name="one_weekly_occurrence"),
)
practice_inbox = Table(
    "practice_inbox",
    metadata,
    Column("occurrence_id", String, ForeignKey("schedule_occurrences.id"), primary_key=True),
    Column("delivered_at", String, nullable=False),
    Column("content", String, nullable=False),
)
