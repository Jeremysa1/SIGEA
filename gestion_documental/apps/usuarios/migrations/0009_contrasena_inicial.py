from django.db import migrations, models


def marcar_sin_ingreso(apps, schema_editor):
    usuario = apps.get_model('usuarios', 'Usuario')
    (usuario.objects.using(schema_editor.connection.alias)
     .filter(last_login__isnull=True).exclude(password__startswith='!').exclude(password='')
     .update(debe_cambiar_contrasena=True))


class Migration(migrations.Migration):
    dependencies = [('usuarios', '0008_email_unico')]
    operations = [
        migrations.AddField(
            model_name='usuario', name='debe_cambiar_contrasena',
            field=models.BooleanField(default=False, verbose_name='Debe cambiar la contraseña inicial'),
        ),
        migrations.RunPython(marcar_sin_ingreso, migrations.RunPython.noop),
    ]
