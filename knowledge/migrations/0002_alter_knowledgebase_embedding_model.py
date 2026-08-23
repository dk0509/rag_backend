from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("knowledge", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="knowledgebase",
            name="embedding_model",
            field=models.CharField(default="gemini-embedding-001", max_length=64),
        ),
    ]
