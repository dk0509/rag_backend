from django.db import migrations, models
import django.db.models.deletion


def seed_permissions(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    Permission.objects.bulk_create([
        Permission(code="manage_knowledge_bases", name="Manage knowledge bases"),
        Permission(code="add_documents", name="Add documents"),
    ])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Permission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.SlugField(max_length=64, unique=True)),
                ("name", models.CharField(max_length=120)),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.CreateModel(
            name="UserPermission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("permission", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="user_grants", to="accounts.permission")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="granted_permissions", to="accounts.user")),
            ],
        ),
        migrations.AddConstraint(
            model_name="userpermission",
            constraint=models.UniqueConstraint(fields=("user", "permission"), name="uniq_user_permission"),
        ),
        migrations.AddField(
            model_name="user",
            name="permissions",
            field=models.ManyToManyField(blank=True, related_name="users", through="accounts.UserPermission", to="accounts.permission"),
        ),
        migrations.RunPython(seed_permissions, migrations.RunPython.noop),
    ]
