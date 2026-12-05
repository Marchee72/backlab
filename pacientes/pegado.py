from precios.models import ObraSocial

ATENDIO = {"yaco": "YACO", "cande": "CANDE", "": ""}


def parsear_filas(texto: str) -> list[dict]:
    """Filas separadas por tab: obra social (grupo o código), paciente, autorización, atendió, notas.
    Cada fila trae `error` ('' si es válida)."""
    por_codigo = {o.codigo.lower(): o for o in ObraSocial.objects.all()}
    por_grupo = {}
    for o in ObraSocial.objects.exclude(grupo=""):
        por_grupo.setdefault(o.grupo.lower(), []).append(o)
    filas = []
    for linea in texto.splitlines():
        if not linea.strip():
            continue
        c = [x.strip() for x in linea.split("\t")] + [""] * 5
        clave = c[0].lower()
        grupo = por_grupo.get(clave, [])
        os_ = por_codigo.get(clave) or (grupo[0] if len(grupo) == 1 else None)
        error = ""
        if len(grupo) > 1 and clave not in por_codigo:
            error = f"el grupo «{c[0]}» tiene varias obras sociales: usá el código"
        elif os_ is None:
            error = f"obra social «{c[0]}» desconocida"
        elif not c[1]:
            error = "falta el nombre del paciente"
        elif c[3].lower() not in ATENDIO:
            error = f"«{c[3]}» no es Yaco ni Cande"
        filas.append({"obra_social": os_, "os_texto": c[0], "nombre": c[1], "autorizacion": c[2],
                      "atendio": ATENDIO.get(c[3].lower(), ""), "atendio_texto": c[3], "notas": c[4], "error": error})
    return filas
