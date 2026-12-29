"""retention

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("message", sa.String(length=300), nullable=False),
        sa.Column("link", sa.String(length=200), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('high_risk', 'failed_import', 'drift', 'assigned')",
            name=op.f("ck_notifications_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["retainiq.users.id"], name=op.f("fk_notifications_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_notifications_user_id_read_at"),
        "notifications",
        ["user_id", "read_at"],
        unique=False,
        schema="retainiq",
    )
    op.create_table(
        "retention_campaigns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("goal", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'completed')", name=op.f("ck_retention_campaigns_status")
        ),
        sa.CheckConstraint(
            "ends_on >= starts_on", name=op.f("ck_retention_campaigns_dates_in_order")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["retainiq.users.id"], name=op.f("fk_retention_campaigns_created_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retention_campaigns")),
        schema="retainiq",
    )
    op.create_table(
        "retention_recommendations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("prediction_id", sa.BigInteger(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'replaced')",
            name=op.f("ck_retention_recommendations_status"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('approved', 'rejected') OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name=op.f("ck_retention_recommendations_decision_has_reviewer"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["retainiq.users.id"],
            name=op.f("fk_retention_recommendations_created_by"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["retainiq.customers.id"],
            name=op.f("fk_retention_recommendations_customer_id"),
        ),
        sa.ForeignKeyConstraint(
            ["prediction_id"],
            ["retainiq.customer_predictions.id"],
            name=op.f("fk_retention_recommendations_prediction_id"),
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["retainiq.users.id"],
            name=op.f("fk_retention_recommendations_reviewed_by"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retention_recommendations")),
        schema="retainiq",
    )
    op.create_index(
        "ix_retention_recommendations_customer",
        "retention_recommendations",
        ["customer_id", sa.literal_column("created_at DESC")],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        "ix_retention_recommendations_status",
        "retention_recommendations",
        ["status", sa.literal_column("created_at DESC")],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        "uq_retention_recommendations_one_pending",
        "retention_recommendations",
        ["customer_id"],
        unique=True,
        schema="retainiq",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "risk_limits",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("medium_from", sa.Double(), nullable=False),
        sa.Column("high_from", sa.Double(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "0 < medium_from AND medium_from < high_from AND high_from < 1",
            name=op.f("ck_risk_limits_limits_in_order"),
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_risk_limits_one_row")),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["retainiq.users.id"], name=op.f("fk_risk_limits_updated_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_risk_limits")),
        schema="retainiq",
    )
    op.create_table(
        "segment_runs",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("customers", sa.Integer(), nullable=False),
        sa.Column("quality", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["retainiq.users.id"], name=op.f("fk_segment_runs_created_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_segment_runs")),
        schema="retainiq",
    )
    op.create_table(
        "campaign_customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("manager_id", sa.Uuid(), nullable=True),
        sa.Column("action_status", sa.String(length=10), nullable=False),
        sa.Column("contacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("monthly_charges", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("estimated_monthly_loss", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action_status IN ('planned', 'contacted')",
            name=op.f("ck_campaign_customers_action_status"),
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["retainiq.retention_campaigns.id"],
            name=op.f("fk_campaign_customers_campaign_id"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["retainiq.customers.id"],
            name=op.f("fk_campaign_customers_customer_id"),
        ),
        sa.ForeignKeyConstraint(
            ["manager_id"], ["retainiq.users.id"], name=op.f("fk_campaign_customers_manager_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campaign_customers")),
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_campaign_customers_customer_id"),
        "campaign_customers",
        ["customer_id"],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_campaign_customers_manager_id"),
        "campaign_customers",
        ["manager_id"],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        "uq_campaign_customers_once",
        "campaign_customers",
        ["campaign_id", "customer_id"],
        unique=True,
        schema="retainiq",
    )
    op.create_table(
        "customer_segments",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("profile", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["retainiq.segment_runs.id"],
            name=op.f("fk_customer_segments_run_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_segments")),
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_customer_segments_run_id"),
        "customer_segments",
        ["run_id"],
        unique=False,
        schema="retainiq",
    )
    op.create_table(
        "campaign_outcomes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_customer_id", sa.Uuid(), nullable=False),
        sa.Column("customer_response", sa.String(length=10), nullable=False),
        sa.Column("retained", sa.Boolean(), nullable=True),
        sa.Column("observed_on", sa.Date(), nullable=False),
        sa.Column("recorded_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "customer_response IN ('accepted', 'declined', 'no_answer')",
            name=op.f("ck_campaign_outcomes_customer_response"),
        ),
        sa.ForeignKeyConstraint(
            ["campaign_customer_id"],
            ["retainiq.campaign_customers.id"],
            name=op.f("fk_campaign_outcomes_campaign_customer_id"),
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by"], ["retainiq.users.id"], name=op.f("fk_campaign_outcomes_recorded_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campaign_outcomes")),
        sa.UniqueConstraint(
            "campaign_customer_id", name=op.f("uq_campaign_outcomes_campaign_customer_id")
        ),
        schema="retainiq",
    )
    op.create_table(
        "segment_members",
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("segment_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["retainiq.customers.id"], name=op.f("fk_segment_members_customer_id")
        ),
        sa.ForeignKeyConstraint(
            ["segment_id"],
            ["retainiq.customer_segments.id"],
            name=op.f("fk_segment_members_segment_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("customer_id", name=op.f("pk_segment_members")),
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_segment_members_segment_id"),
        "segment_members",
        ["segment_id"],
        unique=False,
        schema="retainiq",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_segment_members_segment_id"), table_name="segment_members", schema="retainiq"
    )
    op.drop_table("segment_members", schema="retainiq")
    op.drop_table("campaign_outcomes", schema="retainiq")
    op.drop_index(
        op.f("ix_customer_segments_run_id"), table_name="customer_segments", schema="retainiq"
    )
    op.drop_table("customer_segments", schema="retainiq")
    op.drop_index("uq_campaign_customers_once", table_name="campaign_customers", schema="retainiq")
    op.drop_index(
        op.f("ix_campaign_customers_manager_id"), table_name="campaign_customers", schema="retainiq"
    )
    op.drop_index(
        op.f("ix_campaign_customers_customer_id"),
        table_name="campaign_customers",
        schema="retainiq",
    )
    op.drop_table("campaign_customers", schema="retainiq")
    op.drop_table("segment_runs", schema="retainiq")
    op.drop_table("risk_limits", schema="retainiq")
    op.drop_index(
        "uq_retention_recommendations_one_pending",
        table_name="retention_recommendations",
        schema="retainiq",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.drop_index(
        "ix_retention_recommendations_status",
        table_name="retention_recommendations",
        schema="retainiq",
    )
    op.drop_index(
        "ix_retention_recommendations_customer",
        table_name="retention_recommendations",
        schema="retainiq",
    )
    op.drop_table("retention_recommendations", schema="retainiq")
    op.drop_table("retention_campaigns", schema="retainiq")
    op.drop_index(
        op.f("ix_notifications_user_id_read_at"), table_name="notifications", schema="retainiq"
    )
    op.drop_table("notifications", schema="retainiq")
