# backlab

Back office de un laboratorio clínico: facturación a obras sociales, cobranza, control de diferencias y métricas. Django 5.2, interfaz en castellano.

## Requisitos

- Python 3.11
- PostgreSQL 14 o superior (en producción; en desarrollo alcanza SQLite)
- Un proxy inverso con HTTPS (nginx, Caddy, etc.)

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate        # Windows (Git Bash): source .venv/Scripts/activate
pip install -r requirements.txt
```

Definí las variables de entorno (ver abajo) y después:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py cargar_datos_iniciales
```

`cargar_datos_iniciales` carga los datos base (obras sociales, versiones del NBU, precios). Se puede repetir sin duplicar nada.

## Variables de entorno

| Variable | Qué hace | Ejemplo |
|---|---|---|
| `DEBUG` | `1` es desarrollo (por defecto con `manage.py`). Bajo gunicorn/WSGI el valor por defecto es `0`. En producción poné `0`. | `0` |
| `SECRET_KEY` | Clave secreta de Django. Obligatoria con `DEBUG=0`. | ver abajo |
| `DATABASE_URL` | Base de datos. Obligatoria con `DEBUG=0`. Sin definir (en desarrollo) usa `db.sqlite3`. | `postgres://backlab:CLAVE@localhost:5432/backlab` |
| `ALLOWED_HOSTS` | Hosts permitidos, separados por coma. | `lab.midominio.com` |
| `CSRF_TRUSTED_ORIGINS` | Orígenes confiables para formularios, separados por coma, con esquema. | `https://lab.midominio.com` |
| `SECURE_PROXY_SSL_HEADER` | Poné `1` si el proxy termina HTTPS y envía `X-Forwarded-Proto`. Sin esto, con `DEBUG=0` la redirección a HTTPS entra en bucle detrás de un proxy. | `1` |
| `SECURE_HSTS_SECONDS` | Duración de HSTS en segundos. Por defecto un año. | `31536000` |

Generar una `SECRET_KEY` propia (no la guardes en el repositorio):

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

Con `DEBUG=0`, si falta `SECRET_KEY` o `DATABASE_URL`, la aplicación no arranca y lo dice en el error.

## Usuarios

Todas las pantallas requieren login. Crear el primer usuario:

```bash
python manage.py createsuperuser
```

Los demás se crean desde el admin (`/admin/`, sección Usuarios).

## Importación histórica (una sola vez)

Para traer la planilla de liquidación anterior:

```bash
python manage.py importar_excel_historico --facturas PLANILLA.xlsx --profesional CODIGO \
    [--hoja 2026] [--pacientes LISTADO.xlsx] [--anio 2026]
```

- `--facturas`: xlsx con la hoja de liquidación (obligatorio).
- `--profesional`: código del profesional (obligatorio).
- `--hoja`: nombre de la hoja (por defecto `2026`).
- `--pacientes`: xlsx con la hoja «Listado de pac presentados» (opcional).
- `--anio`: año de las fechas dd/mm, si `--hoja` no es un año de 4 dígitos.

Es una importación única: no la repitas sobre la misma base.

Orden de carga: corré la importación histórica primero y **no subas después los recibos viejos** de las facturas que trae el Excel: su CANCELADO (que entra como AJUSTE) ya incluye esos pagos, y el PAGO del recibo se sumaría y la factura figuraría cobrada de más. Los recibos se suben desde el primero posterior a la planilla.

## Ejecución en producción

**Nunca uses `DEBUG=1` en producción: las páginas de error muestran datos de pacientes.**

```bash
gunicorn backlab.wsgi --bind 127.0.0.1:8000 --workers 3
```

Gunicorn escucha solo en local; el proxy inverso publica el sitio por HTTPS y reenvía a `127.0.0.1:8000`. El proxy tiene que enviar `X-Forwarded-Proto` (pisando cualquier valor del cliente) y hay que definir `SECURE_PROXY_SSL_HEADER=1`. Los archivos estáticos los sirve la propia aplicación (whitenoise) después de `collectstatic`.

## Backups

La base contiene datos sensibles de pacientes (Ley 25.326). Los backups deben guardarse **cifrados** y con acceso restringido, y nunca en un lugar público o compartido.

Backup diario (por ejemplo desde cron):

```bash
pg_dump -Fc "$DATABASE_URL" > backlab-$(date +%F).dump
```

Restaurar en una base vacía:

```bash
createdb backlab_nueva
pg_restore --no-owner -d backlab_nueva backlab-AAAA-MM-DD.dump
```

Probá la restauración de vez en cuando; un backup que nunca se restauró no es un backup.

## Datos reales

La carpeta `assets/` contiene archivos reales (facturas, recibos, planillas) con datos de pacientes y facturación. No está versionada (`.gitignore`) y no debe subirse al repositorio.

## Logs

La aplicación escribe a consola (nivel INFO). Regla del código: en los logs van solo ids, nunca nombres, DNI ni números de afiliado.

## Tests

```bash
pytest
```
