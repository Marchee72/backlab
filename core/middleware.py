def popups_del_admin_enmarcables(get_response):
    """Los popups del admin se muestran en el cajón lateral (un <iframe> del mismo sitio).
    Solo ellos admiten marco, y solo del propio origen; el resto de la app sigue con X-Frame-Options: DENY."""

    def middleware(request):
        response = get_response(request)
        if request.path.startswith("/admin/") and "_popup" in request.GET:
            response["X-Frame-Options"] = "SAMEORIGIN"
        return response

    return middleware
