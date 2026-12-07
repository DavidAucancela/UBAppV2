from django.urls import path

from . import views

urlpatterns = [
    path('clientes/buscar/', views.BuscarClienteView.as_view(), name='bot-buscar-cliente'),
    path('clientes/<int:pk>/', views.ClienteView.as_view(), name='bot-cliente'),
    path('clientes/<int:pk>/servicios/', views.ServiciosClienteView.as_view(), name='bot-servicios'),
    path('paquetes/buscar/', views.BuscarPaqueteView.as_view(), name='bot-buscar-paquete'),
    path('paquetes/<int:pk>/', views.PaqueteView.as_view(), name='bot-paquete'),
    path('paquetes/<int:pk>/factura/', views.FacturaPaqueteView.as_view(), name='bot-factura'),
    path('prealertas/', views.PrealertaView.as_view(), name='bot-prealerta'),
    path('mensajes/', views.MensajesView.as_view(), name='bot-mensajes'),
    path('mensajes/tomar/', views.TomarMensajesView.as_view(), name='bot-tomar-mensajes'),
    path('conversaciones/<str:lead_id>/', views.ConversacionView.as_view(), name='bot-conversacion'),
    path('registros/', views.RegistrosView.as_view(), name='bot-registros'),
    path('reporte/', views.ReporteView.as_view(), name='bot-reporte'),
]
