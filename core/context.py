from .models import ConfiguracionLaboratorio


def laboratorio(request):
    # defer: el logo solo se lee en /logo, no en cada página
    conf = ConfiguracionLaboratorio.objects.defer("logo").filter(pk=1).first()
    conf = conf or ConfiguracionLaboratorio()
    conf.tiene_logo = ConfiguracionLaboratorio.con_logo().exists()
    return {"laboratorio": conf}
