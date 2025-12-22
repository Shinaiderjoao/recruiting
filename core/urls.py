"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from app_principal import views

app_name = 'app_principal'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.landpage, name='landpage'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # django-allauth urls (if package installed)
    path('accounts/', include('allauth.urls')),

    # fallback signup endpoint for the modal to post to when allauth is not installed
    path('signup/', views.signup, name='signup'),
    
    # User dashboard and essay management
    path('dashboard/', views.user_dashboard, name='user_dashboard'),
    
    # Student pages (separated templates/pages, no Alpine view switching)
    path('aluno/dashboard/', views.student_dashboard, name='student_dashboard'),
    path('aluno/redacoes/', views.student_essays, name='student_essays'),
    path('aluno/enviar-redacao/', views.student_submit, name='student_submit'),

    path('essay/submit/', views.submit_essay, name='submit_essay'),
    path('essay/<int:essay_id>/evaluate/', views.evaluate_essay, name='evaluate_essay'),
    path('essay/<int:essay_id>/delete/', views.delete_essay, name='delete_essay'),
    
    # Messages/Chat
    path('messages/', views.messages_view, name='messages'),
    path('messages/send/', views.send_message, name='send_message'),
    path('messages/get/', views.get_messages, name='get_messages'),
    path('messages/<int:user_id>/', views.get_messages, name='get_messages'),
]

# Custom 404 handler
handler404 = views.custom_404_view