"""initial tables

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("external_id", sa.String(length=50), nullable=False),
        sa.Column("gender", sa.String(length=10), nullable=True),
        sa.Column("is_senior", sa.Boolean(), nullable=True),
        sa.Column("has_partner", sa.Boolean(), nullable=True),
        sa.Column("has_dependents", sa.Boolean(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("data_source", sa.String(length=20), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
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
            "data_source IN ('telco_dataset', 'import', 'manual')",
            name=op.f("ck_customers_data_source"),
        ),
        sa.CheckConstraint("gender IN ('Female', 'Male')", name=op.f("ck_customers_gender")),
        sa.CheckConstraint("status IN ('active', 'churned')", name=op.f("ck_customers_status")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        schema="retainiq",
    )
    op.create_index(
        "uq_customers_external_id",
        "customers",
        ["external_id"],
        unique=True,
        schema="retainiq",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "model_versions",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("version", sa.String(length=60), nullable=False),
        sa.Column("algorithm", sa.String(length=50), nullable=False),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.Column("decision_threshold", sa.Double(), nullable=False),
        sa.Column("importance", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_versions")),
        sa.UniqueConstraint("version", name=op.f("uq_model_versions_version")),
        schema="retainiq",
    )
    op.create_index(
        "uq_model_versions_one_active",
        "model_versions",
        ["is_active"],
        unique=True,
        schema="retainiq",
        postgresql_where=sa.text("is_active"),
    )
    op.create_table(
        "roles",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("name", name=op.f("uq_roles_name")),
        schema="retainiq",
    )
    op.create_table(
        "customer_predictions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=False),
        sa.Column("churn_probability", sa.Double(), nullable=False),
        sa.Column("risk_category", sa.String(length=10), nullable=False),
        sa.Column("contact_recommended", sa.Boolean(), nullable=False),
        sa.Column("monthly_charges_at_scoring", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("input_features", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("contributions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "predicted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "risk_category IN ('Low', 'Medium', 'High')",
            name=op.f("ck_customer_predictions_risk_category"),
        ),
        sa.CheckConstraint(
            "churn_probability BETWEEN 0 AND 1", name=op.f("ck_customer_predictions_probability")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["retainiq.customers.id"],
            name=op.f("fk_customer_predictions_customer_id"),
        ),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["retainiq.model_versions.id"],
            name=op.f("fk_customer_predictions_model_version_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_predictions")),
        schema="retainiq",
    )
    op.create_index(
        "ix_customer_predictions_latest",
        "customer_predictions",
        ["customer_id", sa.literal_column("predicted_at DESC")],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_customer_predictions_model_version_id"),
        "customer_predictions",
        ["model_version_id"],
        unique=False,
        schema="retainiq",
    )
    op.create_table(
        "model_metrics",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=False),
        sa.Column("dataset", sa.String(length=30), nullable=False),
        sa.Column("metric_name", sa.String(length=50), nullable=False),
        sa.Column("metric_value", sa.Double(), nullable=False),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["retainiq.model_versions.id"],
            name=op.f("fk_model_metrics_model_version_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_metrics")),
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_model_metrics_model_version_id_dataset_metric_name"),
        "model_metrics",
        ["model_version_id", "dataset", "metric_name"],
        unique=True,
        schema="retainiq",
    )
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("contract_type", sa.String(length=20), nullable=True),
        sa.Column("internet_service", sa.String(length=20), nullable=True),
        sa.Column("payment_method", sa.String(length=40), nullable=True),
        sa.Column("paperless_billing", sa.Boolean(), nullable=True),
        sa.Column("service_options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tenure_months", sa.Integer(), nullable=True),
        sa.Column("monthly_charges", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("total_charges", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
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
            "contract_type IN ('Month-to-month', 'One year', 'Two year')",
            name=op.f("ck_subscriptions_contract_type"),
        ),
        sa.CheckConstraint(
            "internet_service IN ('DSL', 'Fiber optic', 'No')",
            name=op.f("ck_subscriptions_internet_service"),
        ),
        sa.CheckConstraint(
            "payment_method IN ('Bank transfer (automatic)', 'Credit card (automatic)', 'Electronic check', 'Mailed check')",
            name=op.f("ck_subscriptions_payment_method"),
        ),
        sa.CheckConstraint(
            "monthly_charges >= 0", name=op.f("ck_subscriptions_monthly_not_negative")
        ),
        sa.CheckConstraint("tenure_months >= 0", name=op.f("ck_subscriptions_tenure_not_negative")),
        sa.CheckConstraint("total_charges >= 0", name=op.f("ck_subscriptions_total_not_negative")),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["retainiq.customers.id"], name=op.f("fk_subscriptions_customer_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subscriptions")),
        schema="retainiq",
    )
    op.create_index(
        "ix_subscriptions_customer_id",
        "subscriptions",
        ["customer_id"],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        "uq_subscriptions_one_current",
        "subscriptions",
        ["customer_id"],
        unique=True,
        schema="retainiq",
        postgresql_where=sa.text("is_current"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=100), nullable=False),
        sa.Column("role_id", sa.SmallInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
        sa.ForeignKeyConstraint(["role_id"], ["retainiq.roles.id"], name=op.f("fk_users_role_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        schema="retainiq",
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.String(length=60), nullable=True),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["retainiq.users.id"], name=op.f("fk_audit_logs_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_audit_logs_created_at"),
        "audit_logs",
        ["created_at"],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_audit_logs_entity_type_entity_id"),
        "audit_logs",
        ["entity_type", "entity_id"],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_audit_logs_user_id"), "audit_logs", ["user_id"], unique=False, schema="retainiq"
    )
    op.create_table(
        "data_ingestion_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("started_by", sa.Uuid(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("rows_added", sa.Integer(), nullable=False),
        sa.Column("rows_skipped", sa.Integer(), nullable=False),
        sa.Column("issues", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'failed')", name=op.f("ck_data_ingestion_jobs_status")
        ),
        sa.ForeignKeyConstraint(
            ["started_by"], ["retainiq.users.id"], name=op.f("fk_data_ingestion_jobs_started_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_ingestion_jobs")),
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_data_ingestion_jobs_started_by"),
        "data_ingestion_jobs",
        ["started_by"],
        unique=False,
        schema="retainiq",
    )
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["retainiq.users.id"], name=op.f("fk_refresh_tokens_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_refresh_tokens_family_id"),
        "refresh_tokens",
        ["family_id"],
        unique=False,
        schema="retainiq",
    )
    op.create_index(
        op.f("ix_refresh_tokens_user_id"),
        "refresh_tokens",
        ["user_id"],
        unique=False,
        schema="retainiq",
    )

    op.bulk_insert(
        sa.table("roles", sa.column("id"), sa.column("name"), schema="retainiq"),
        [
            {"id": 1, "name": "admin"},
            {"id": 2, "name": "analyst"},
            {"id": 3, "name": "customer_success_manager"},
        ],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_refresh_tokens_user_id"), table_name="refresh_tokens", schema="retainiq")
    op.drop_index(
        op.f("ix_refresh_tokens_family_id"), table_name="refresh_tokens", schema="retainiq"
    )
    op.drop_table("refresh_tokens", schema="retainiq")
    op.drop_index(
        op.f("ix_data_ingestion_jobs_started_by"),
        table_name="data_ingestion_jobs",
        schema="retainiq",
    )
    op.drop_table("data_ingestion_jobs", schema="retainiq")
    op.drop_index(op.f("ix_audit_logs_user_id"), table_name="audit_logs", schema="retainiq")
    op.drop_index(
        op.f("ix_audit_logs_entity_type_entity_id"), table_name="audit_logs", schema="retainiq"
    )
    op.drop_index(op.f("ix_audit_logs_created_at"), table_name="audit_logs", schema="retainiq")
    op.drop_table("audit_logs", schema="retainiq")
    op.drop_table("users", schema="retainiq")
    op.drop_index(
        "uq_subscriptions_one_current",
        table_name="subscriptions",
        schema="retainiq",
        postgresql_where=sa.text("is_current"),
    )
    op.drop_index("ix_subscriptions_customer_id", table_name="subscriptions", schema="retainiq")
    op.drop_table("subscriptions", schema="retainiq")
    op.drop_index(
        op.f("ix_model_metrics_model_version_id_dataset_metric_name"),
        table_name="model_metrics",
        schema="retainiq",
    )
    op.drop_table("model_metrics", schema="retainiq")
    op.drop_index(
        op.f("ix_customer_predictions_model_version_id"),
        table_name="customer_predictions",
        schema="retainiq",
    )
    op.drop_index(
        "ix_customer_predictions_latest", table_name="customer_predictions", schema="retainiq"
    )
    op.drop_table("customer_predictions", schema="retainiq")
    op.drop_table("roles", schema="retainiq")
    op.drop_index(
        "uq_model_versions_one_active",
        table_name="model_versions",
        schema="retainiq",
        postgresql_where=sa.text("is_active"),
    )
    op.drop_table("model_versions", schema="retainiq")
    op.drop_index(
        "uq_customers_external_id",
        table_name="customers",
        schema="retainiq",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_table("customers", schema="retainiq")
