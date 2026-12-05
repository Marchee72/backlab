from .models import Diferencia


def pendientes(request):
    if not request.user.is_authenticated:
        return {}
    return {"pendientes": Diferencia.objects.filter(estado="PENDIENTE").count()}
