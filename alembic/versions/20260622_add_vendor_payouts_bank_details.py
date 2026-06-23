"""add vendor payouts and bank details

Revision ID: 20260622_add_vendor_payouts_bank_details
Revises: 20260622_add_refresh_and_refunds
Create Date: 2026-06-22 00:10:00.000000
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '20260622_add_vendor_payouts_bank_details'
down_revision = '20260622_add_refresh_and_refunds'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('bank_name', sa.String(), nullable=True))
    op.add_column('users', sa.Column('bank_account_number', sa.String(), nullable=True))
    op.add_column('users', sa.Column('bank_code', sa.String(), nullable=True))
    op.add_column('users', sa.Column('recipient_code', sa.String(), nullable=True))

    op.create_table(
        'vendor_payouts',
        sa.Column('id', sa.Integer(), primary_key=True, nullable=False),
        sa.Column('vendor_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id'), nullable=False),
        sa.Column('amount', sa.Float(), nullable=False),
        sa.Column('status', sa.String(), nullable=False, server_default='pending'),
        sa.Column('transfer_code', sa.String(), nullable=True),
        sa.Column('reference', sa.String(), nullable=False, unique=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
    )


def downgrade():
    op.drop_table('vendor_payouts')
    op.drop_column('users', 'recipient_code')
    op.drop_column('users', 'bank_code')
    op.drop_column('users', 'bank_account_number')
    op.drop_column('users', 'bank_name')
