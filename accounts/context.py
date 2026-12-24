def navigation(request):
    route = request.resolver_match
    if route and route.namespace == "products":
        if route.url_name in ("categories", "category") or request.GET.get("category"):
            current_section = "categories"
        elif route.url_name in ("discover", "detail"):
            current_section = "discover"
        else:
            current_section = "you"
    elif route and route.namespace == "community" and route.url_name.startswith(("problem", "proposal")):
        current_section = "problems"
    elif route and route.namespace == "validation":
        current_section = "you" if route.url_name == "analytics" else "discover"
    elif route and route.url_name == "home":
        current_section = "home"
    else:
        current_section = "you"
    if not request.user.is_authenticated:
        return {"spark_appearance": "dark" if request.COOKIES.get("spark_theme") == "dark" else "light", "creator_mode": False, "current_section": current_section}
    from community.models import Notification

    profile = request.user.profile
    return {
        "spark_appearance": "dark" if profile.appearance == "dark" else "light",
        "current_section": current_section,
        "creator_mode": profile.is_creator and request.session.get("mode") == "creator",
        "has_unread_notifications": Notification.objects.filter(user=request.user, read_at__isnull=True).exists(),
    }
