from django.db import migrations


CATEGORIES = (
    ("AI tools", "ai-tools"),
    ("Business", "business"),
    ("Creative projects", "creative-projects"),
    ("Developer tools", "developer-tools"),
    ("Education", "education"),
    ("Health and wellbeing", "health-and-wellbeing"),
    ("Home and everyday life", "everyday-life"),
    ("Physical products", "physical-products"),
    ("Productivity", "productivity"),
    ("Services", "services"),
    ("Community", "community"),
    ("Other", "other"),
)


def add_categories(apps, schema_editor):
    Category = apps.get_model("products", "Category")
    Category.objects.using(schema_editor.connection.alias).bulk_create(
        [Category(name=name, slug=slug) for name, slug in CATEGORIES],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):
    dependencies = [("products", "0001_initial")]
    operations = [migrations.RunPython(add_categories, migrations.RunPython.noop)]
