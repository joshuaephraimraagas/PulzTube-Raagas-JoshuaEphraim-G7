from django.shortcuts import render


def custom_page_not_found(request, exception=None):
    """Custom 404 error handler rendering PulzTube's styled 404 page."""
    return render(request, '404.html', status=404)


def custom_permission_denied(request, exception=None):
    """Custom 403 error handler rendering PulzTube's styled 403 page."""
    return render(request, '403.html', status=403)


def custom_server_error(request):
    """Custom 500 error handler rendering a self-contained PulzTube 500 page."""
    return render(request, '500.html', status=500)
