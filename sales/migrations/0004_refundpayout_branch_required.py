"""Schema migration: every refund note now has a branch (filled by 0003)."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Make `CustomerRefundPayout.branch` required."""

    dependencies = [
        ("sales", "0003_fill_refundpayout_branch"),
    ]

    operations = [
        migrations.AlterField(
            model_name="customerrefundpayout",
            name="branch",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="refund_payouts",
                to="company.branch",
            ),
        ),
    ]
