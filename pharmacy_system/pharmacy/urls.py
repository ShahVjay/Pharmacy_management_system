from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    # Authentication
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    
    # Dashboard
    path('', views.dashboard, name='dashboard'),
    
    # Medicine Management
    path('medicines/', views.medicine_list, name='medicine_list'),
    path('medicines/add/', views.add_medicine, name='add_medicine'),
    path('medicines/edit/<int:pk>/', views.edit_medicine, name='edit_medicine'),
    path('medicines/delete/<int:pk>/', views.delete_medicine, name='delete_medicine'),
    path('medicines/search/', views.search_medicines, name='search_medicines'),
    
    # Sales
    path('sales/', views.sale_list, name='sale_list'),
    path('sales/new/', views.new_sale, name='new_sale'),
    path('sales/view/<int:pk>/', views.view_sale, name='view_sale'),
    
    # Purchases
    path('purchases/', views.purchase_list, name='purchase_list'),
    path('purchases/new/', views.new_purchase, name='new_purchase'),
    path('purchases/view/<int:pk>/', views.view_purchase, name='view_purchase'),
    
    # Suppliers
    path('suppliers/', views.supplier_list, name='supplier_list'),
    path('suppliers/add/', views.add_supplier, name='add_supplier'),
    path('suppliers/edit/<int:pk>/', views.edit_supplier, name='edit_supplier'),
    path('suppliers/delete/<int:pk>/', views.delete_supplier, name='delete_supplier'),
    
    # Reports and Alerts
    path('notifications/', views.notifications, name='notifications'),
    path('mark_as_read/', views.mark_as_read, name='mark_as_read'),
    path('reports/', views.reports, name='reports'),
    
    # AJAX endpoints
    path('api/medicine-search/', views.medicine_search_api, name='medicine_search_api'),
]
