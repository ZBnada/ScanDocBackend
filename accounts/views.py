from rest_framework import viewsets, permissions, status
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework.response import Response
from django.contrib.auth import authenticate, get_user_model
from django.core.mail import send_mail, EmailMultiAlternatives
from django.conf import settings
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.utils import timezone

from knox.models import AuthToken

from .models import PasswordResetToken
from .serializers import (
    RegisterSerializer, 
    LoginSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
    UserDetailSerializer
)

User = get_user_model()


# ==================== TES VIEWSETS EXISTANTS ====================

class RegisterViewset(viewsets.ViewSet):
    permission_classes = [permissions.AllowAny]

    def create(self, request):
        serializer = RegisterSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            return Response({
                "id": user.id,
                "email": user.email,
                "role": user.role,
                "image": request.build_absolute_uri(user.image.url) if user.image else None
            })
        return Response(serializer.errors, status=400)


class LoginViewset(viewsets.ViewSet):
    permission_classes = [permissions.AllowAny]

    def create(self, request):
        serializer = LoginSerializer(data=request.data)
        if serializer.is_valid():
            email = serializer.validated_data["email"]
            password = serializer.validated_data["password"]
            user = authenticate(request, email=email, password=password)
            if user:
                _, token = AuthToken.objects.create(user)
                return Response({
                    "user": {
                        "id": user.id, 
                        "email": user.email, 
                        "role": user.role,
                        "image": request.build_absolute_uri(user.image.url) if user.image else None
                    },
                    "token": token
                })
            return Response({"error": "Invalid credentials"}, status=401)
        return Response(serializer.errors, status=400)


class UserViewset(viewsets.ViewSet):
    permission_classes = [permissions.IsAuthenticated]

    def list(self, request):
        # Seuls les admins peuvent voir tous les utilisateurs
        if request.user.role != 'admin':
            return Response({"error": "Permission denied"}, status=403)

        users = User.objects.all()
        data = [{"id": u.id, "email": u.email, "role": u.role} for u in users]
        return Response(data)
    
    @action(detail=False, methods=['get'])
    def me(self, request):
        """Récupérer les informations de l'utilisateur connecté"""
        serializer = UserDetailSerializer(request.user, context={'request': request})
        return Response(serializer.data)


# ==================== NOUVELLES VIEWS POUR RESET PASSWORD ====================

class PasswordResetViewset(viewsets.ViewSet):
    """
    ViewSet pour gérer la réinitialisation de mot de passe
    """
    permission_classes = [permissions.AllowAny]
    
    @action(detail=False, methods=['post'], url_path='request')
    def request_reset(self, request):
        """
        Endpoint: POST /api/accounts/password-reset/request/
        Body: { "email": "user@example.com" }
        
        Envoie un email avec un lien de réinitialisation
        """
        serializer = PasswordResetRequestSerializer(data=request.data)
        
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        email = serializer.validated_data['email']
        
        try:
            user = User.objects.get(email=email)
            
            # Invalider les anciens tokens non utilisés de cet utilisateur
            PasswordResetToken.objects.filter(
                user=user,
                used=False
            ).update(used=True)
            
            # Créer un nouveau token
            reset_token = PasswordResetToken.objects.create(
                user=user,
                ip_address=self._get_client_ip(request)
            )
            
            # Construire l'URL de réinitialisation
            frontend_url = getattr(settings, 'FRONTEND_URL', 'http://localhost:5173')
            reset_url = f"{frontend_url}/reset-password/confirm?token={reset_token.token}"
            
            # Envoyer l'email
            self._send_reset_email(user, reset_url)
            
        except User.DoesNotExist:
            # Ne pas révéler si l'email existe ou non (sécurité)
            pass
        
        # Toujours retourner un message de succès
        return Response({
            'message': 'If an account exists with this email, a password reset link has been sent.',
            'success': True
        }, status=status.HTTP_200_OK)
    
    @action(detail=False, methods=['get'], url_path='validate/(?P<token>[^/.]+)')
    def validate_token(self, request, token=None):
        """
        Endpoint: GET /api/accounts/password-reset/validate/{token}/
        
        Vérifie si un token est valide
        """
        try:
            reset_token = PasswordResetToken.objects.get(token=token)
            
            if reset_token.is_valid():
                return Response({
                    'valid': True,
                    'message': 'Token is valid'
                }, status=status.HTTP_200_OK)
            else:
                error_message = 'This reset link has already been used.' if reset_token.used else 'This reset link has expired.'
                return Response({
                    'valid': False,
                    'error': error_message
                }, status=status.HTTP_400_BAD_REQUEST)
                
        except PasswordResetToken.DoesNotExist:
            return Response({
                'valid': False,
                'error': 'Invalid reset token'
            }, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=False, methods=['post'], url_path='confirm')
    def confirm_reset(self, request):
        """
        Endpoint: POST /api/accounts/password-reset/confirm/
        Body: {
            "token": "abc123...",
            "new_password": "NewPass123!",
            "confirm_password": "NewPass123!"
        }
        
        Réinitialise le mot de passe avec un nouveau
        """
        serializer = PasswordResetConfirmSerializer(data=request.data)
        
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        # Le serializer gère la logique de réinitialisation
        user = serializer.save()
        
        # Optionnel: Invalider tous les tokens Knox existants (déconnexion forcée)
        # AuthToken.objects.filter(user=user).delete()
        
        return Response({
            'message': 'Password has been reset successfully',
            'success': True
        }, status=status.HTTP_200_OK)
    
    # ==================== MÉTHODES UTILITAIRES ====================
    
    def _get_client_ip(self, request):
        """Récupère l'adresse IP du client"""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip
    
    def _send_reset_email(self, user, reset_url):
        """
        Envoie l'email de réinitialisation
        Tu peux personnaliser ce template
        """
        subject = 'Password Reset Request'
        
        # Template HTML pour l'email
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
        </head>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
            <div style="background-color: #f8f9fa; padding: 20px; border-radius: 10px;">
                <h2 style="color: #4F46E5; margin-bottom: 20px;">Password Reset Request</h2>
                
                <p>Hello {user.email},</p>
                
                <p>You have requested to reset your password. Click the button below to reset it:</p>
                
                <div style="text-align: center; margin: 30px 0;">
                    <a href="{reset_url}" 
                       style="background-color: #4F46E5; 
                              color: white; 
                              padding: 12px 30px; 
                              text-decoration: none; 
                              border-radius: 5px; 
                              display: inline-block;
                              font-weight: bold;">
                        Reset Password
                    </a>
                </div>
                
                <p style="color: #666; font-size: 14px;">
                    <strong>This link will expire in 1 hour.</strong>
                </p>
                
                <p style="color: #666; font-size: 14px;">
                    If the button doesn't work, copy and paste this link into your browser:
                </p>
                <p style="word-break: break-all; color: #4F46E5; font-size: 12px;">
                    {reset_url}
                </p>
                
                <hr style="border: none; border-top: 1px solid #ddd; margin: 30px 0;">
                
                <p style="color: #999; font-size: 12px;">
                    If you didn't request this password reset, please ignore this email or contact support if you have concerns.
                </p>
                
                <p style="color: #999; font-size: 12px;">
                    Best regards,<br>
                    Your Team
                </p>
            </div>
        </body>
        </html>
        """
        
        plain_content = strip_tags(html_content)
        
        # Envoyer l'email
        try:
            msg = EmailMultiAlternatives(
                subject=subject,
                body=plain_content,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[user.email]
            )
            msg.attach_alternative(html_content, "text/html")
            msg.send()
            
            print(f"✅ Email sent to {user.email}")
            print(f"🔗 Reset URL: {reset_url}")
            
        except Exception as e:
            print(f"❌ Error sending email: {str(e)}")
            # En développement, au moins afficher le lien dans la console
            print(f"🔗 Reset URL (console): {reset_url}")


# ==================== VIEW ALTERNATIVE BASÉE SUR APIView ====================
# Si tu préfères des vues simples au lieu de ViewSet

from rest_framework.views import APIView

class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Alternative à PasswordResetViewset.request_reset"""
        serializer = PasswordResetRequestSerializer(data=request.data)
        # ... même logique que ci-dessus
        pass


class PasswordResetValidateView(APIView):
    permission_classes = [permissions.AllowAny]
    
    def get(self, request, token):
        """Alternative à PasswordResetViewset.validate_token"""
        # ... même logique que ci-dessus
        pass


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Alternative à PasswordResetViewset.confirm_reset"""
        # ... même logique que ci-dessus
        pass