from .models import ConfiguracionLaboratorio


def laboratorio(request):
    # defer: el logo solo se lee en /logo, no en cada página
    conf = ConfiguracionLaboratorio.objects.defer("logo").filter(pk=1).first()
    return {"laboratorio": conf or ConfiguracionLaboratorio()}
