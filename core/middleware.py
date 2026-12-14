def popups_del_admin_enmarcables(get_response):
    """Los popups del admin se muestran en el cajón lateral (un <iframe> del mismo sitio).
    Solo ellos admiten marco, y solo del propio origen; el resto de la app sigue con X-Frame-Options: DENY."""

    def middleware(request):
        response = get_response(request)
        # en el POST también: desde una lista filtrada Django saca _popup de la URL de guardado
        if request.path.startswith("/admin/") and ("_popup" in request.GET or "_popup" in request.POST):
            response["X-Frame-Options"] = "SAMEORIGIN"
        return response

    return middleware
