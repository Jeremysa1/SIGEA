from django.db import migrations, models
from django.db.models.functions import Lower


def comprobar_duplicados(apps, schema_editor):
    usuarios = apps.get_model('usuarios', 'Usuario').objects.using(schema_editor.connection.alias)
    duplicados = (usuarios.exclude(email='').annotate(correo=Lower('email')).values('correo')
                  .annotate(total=models.Count('pk')).filter(total__gt=1))
    if duplicados.exists():
        raise RuntimeError('Hay correos duplicados en usuarios. Resuélvelos antes de aplicar '
                           'usuarios.0008_email_unico; no se han eliminado ni fusionado cuentas.')


class Migration(migrations.Migration):
    dependencies = [('usuarios', '0007_usuario_usr_rol_idx')]
    operations = [
        migrations.RunPython(comprobar_duplicados, migrations.RunPython.noop),
        migrations.AddConstraint('usuario', models.UniqueConstraint(
            Lower('email'), condition=~models.Q(email=''), name='usr_email_unico_ci')),
    ]
