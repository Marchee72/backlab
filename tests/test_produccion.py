import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
CLAVE = "k8#Zp2!vQ9wLx5@Rt7&Nm3$Hj6^Bc1*Ds4(Fg0)Ya8-Ue2+Io5=Wq7_Tz9~Xr3"


def _manage(*args, **env):
    """Corre manage.py en un proceso nuevo para que settings.py relea el entorno."""
    base = {k: v for k, v in os.environ.items()
            if k not in ("DEBUG", "SECRET_KEY", "DATABASE_URL", "DJANGO_SETTINGS_MODULE")}
    return subprocess.run([sys.executable, "manage.py", *args], cwd=RAIZ, env={**base, **env},
                          capture_output=True, text=True, timeout=120)


PROD = {"DEBUG": "0", "SECRET_KEY": CLAVE, "DATABASE_URL": "sqlite:///prueba.sqlite3",
        "ALLOWED_HOSTS": "lab.example.com", "CSRF_TRUSTED_ORIGINS": "https://lab.example.com"}


def test_check_deploy():
    r = _manage("check", "--deploy", "--fail-level", "WARNING", **PROD)
    assert r.returncode == 0, r.stdout + r.stderr


def test_produccion_sin_secret_key_falla():
    r = _manage("check", **{**PROD, "SECRET_KEY": ""})
    assert r.returncode != 0 and "ImproperlyConfigured" in r.stderr and "SECRET_KEY" in r.stderr


def test_produccion_con_secret_key_de_desarrollo_falla():
    r = _manage("check", **{**PROD, "SECRET_KEY": "dev-insegura-cambiar-en-produccion"})
    assert r.returncode != 0 and "ImproperlyConfigured" in r.stderr


def test_produccion_sin_database_url_falla():
    r = _manage("check", **{k: v for k, v in PROD.items() if k != "DATABASE_URL"})
    assert r.returncode != 0 and "DATABASE_URL" in r.stderr


def test_desarrollo_sin_variables_funciona():
    assert _manage("check").returncode == 0


def test_csrf_origins_y_proxy_desde_entorno():
    code = ("from django.conf import settings as s; "
            "print(s.CSRF_TRUSTED_ORIGINS, s.SECURE_PROXY_SSL_HEADER)")
    r = _manage("shell", "-c", code, **PROD, SECURE_PROXY_SSL_HEADER="1")
    assert "['https://lab.example.com'] ('HTTP_X_FORWARDED_PROTO', 'https')" in r.stdout, r.stderr


def test_base_no_pide_fuentes_externas():
    assert "googleapis" not in (RAIZ / "core/templates/base.html").read_text(encoding="utf-8")
