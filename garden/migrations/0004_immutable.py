from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("garden", "0003_challenge_enrollment")]
    operations = [
        migrations.RunSQL(
            """
    CREATE FUNCTION garden_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'Reward entries are immutable'; END $$;
    CREATE TRIGGER protect_ledger BEFORE UPDATE OR DELETE ON garden_rewardentry
    FOR EACH ROW EXECUTE FUNCTION garden_immutable();
    """,
            "DROP TRIGGER protect_ledger ON garden_rewardentry; DROP FUNCTION garden_immutable();",
        )
    ]
