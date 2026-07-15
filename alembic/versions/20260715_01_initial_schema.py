from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "20260715_01"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


currency = postgresql.ENUM("RUB", "USD", "EUR", name="currency", create_type=False)
category = postgresql.ENUM(
    "SUBSCRIPTION", "WARRANTY", "BILL", "INSURANCE", name="category", create_type=False
)
recurrence = postgresql.ENUM(
    "MONTHLY", "QUARTERLY", "YEARLY", name="recurrence", create_type=False
)
obligation_status = postgresql.ENUM(
    "ACTIVE", "CANCELLED", "EXPIRED", name="obligation_status", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    currency.create(bind, checkfirst=True)
    category.create(bind, checkfirst=True)
    recurrence.create(bind, checkfirst=True)
    obligation_status.create(bind, checkfirst=True)

    op.create_table(
        "obligations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", currency, nullable=False),
        sa.Column("category", category, nullable=False),
        sa.Column("recurrence", recurrence, nullable=True),
        sa.Column("next_payment_date", sa.Date(), nullable=False),
        sa.Column("status", obligation_status, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_obligations_title", "obligations", ["title"])
    op.create_index(
        "ix_obligations_next_payment_date", "obligations", ["next_payment_date"]
    )
    op.create_index("ix_obligations_status", "obligations", ["status"])

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("obligation_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", currency, nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["obligation_id"], ["obligations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_payments_obligation_id", "payments", ["obligation_id"])


def downgrade() -> None:
    op.drop_index("ix_payments_obligation_id", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_obligations_status", table_name="obligations")
    op.drop_index("ix_obligations_next_payment_date", table_name="obligations")
    op.drop_index("ix_obligations_title", table_name="obligations")
    op.drop_table("obligations")

    bind = op.get_bind()
    obligation_status.drop(bind, checkfirst=True)
    recurrence.drop(bind, checkfirst=True)
    category.drop(bind, checkfirst=True)
    currency.drop(bind, checkfirst=True)

