from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

v1_patterns = [
    path('token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),

    path('usuarios/', include('apps.usuarios.urls')),
    path('envios/', include('apps.archivos.urls')),
    path('busqueda/', include('apps.busqueda.urls')),
    path('notificaciones/', include('apps.notificaciones.urls')),
    path('metricas/', include('apps.metricas.urls')),
    path('bot/', include('apps.bot.urls')),  # API del bot de WhatsApp (cabecera X-Bot-Token)
]

urlpatterns = [
    path('admin/', admin.site.urls),

    path('api/v1/', include(v1_patterns)),

    # Health check sin versión (no es parte de la API pública)
    path('api/health/', include('apps.core.urls')),

    # OpenAPI schema y UIs
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
]

# Servir archivos media en desarrollo
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
