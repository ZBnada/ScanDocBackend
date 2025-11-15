from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import (
    RegisterViewset, 
    LoginViewset, 
    UserViewset,
    PasswordResetViewset
)

# Router pour les ViewSets
router = DefaultRouter()
router.register('register', RegisterViewset, basename='register')
router.register('login', LoginViewset, basename='login')
router.register('users', UserViewset, basename='users')
router.register('password-reset', PasswordResetViewset, basename='password-reset')

urlpatterns = router.urls

# ==================== EXPLICATION DES ROUTES GÉNÉRÉES ====================
"""
 ces endpoints:

AUTHENTIFICATION (tes routes existantes):
├── POST   /api/accounts/register/              - Créer un compte
├── POST   /api/accounts/login/                 - Se connecter
├── GET    /api/accounts/users/                 - Lister les users (admin only)
└── GET    /api/accounts/users/me/              - Infos user connecté

RESET PASSWORD (nouvelles routes):
├── POST   /api/accounts/password-reset/request/          - Demander un reset
├── GET    /api/accounts/password-reset/validate/{token}/ - Valider un token
└── POST   /api/accounts/password-reset/confirm/          - Confirmer le reset

"""
