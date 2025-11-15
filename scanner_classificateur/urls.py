from django.contrib import admin
from django.urls import path, include
from knox import views as knox_views
from django.conf import settings
from django.conf.urls.static import static
from rest_framework.routers import DefaultRouter
from rest_framework.response import Response
from rest_framework.decorators import api_view

# === Vue racine personnalisée ===
@api_view(['GET'])
def api_root(request):
    return Response({
        "accounts": request.build_absolute_uri("/api/accounts/"),
        "admin_management": request.build_absolute_uri("/api/adminmanagement/"),
        "logout": request.build_absolute_uri("/api/logout/"),
        "logout_all": request.build_absolute_uri("/api/logoutall/"),
        "password_reset": request.build_absolute_uri("/api/password_reset/")
    })


urlpatterns = [
    path('', api_root, name='api-root'),  # 👈 racine API visible sur http://localhost:8000/
    path('admin/', admin.site.urls),  # Django admin
    path('accounts/', include('accounts.urls')),  # login/register
    path('api/adminmanagement/', include('adminmanagement.urls')),  # gestion users par admin

    # Logout Knox
    path('api/logout/', knox_views.LogoutView.as_view(), name='knox_logout'),
    path('api/logoutall/', knox_views.LogoutAllView.as_view(), name='knox_logoutall'),

    # Password reset
    path('api/password_reset/', include('django_rest_passwordreset.urls', namespace='password_reset')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
