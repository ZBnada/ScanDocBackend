from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from .models import PasswordResetToken

User = get_user_model()


# ==================== TES SERIALIZERS EXISTANTS ====================

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField()

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret.pop('password', None)
        return ret


class RegisterSerializer(serializers.ModelSerializer):
    role = serializers.ChoiceField(
        choices=User.ROLE_CHOICES,
        default='user'
    )
    image = serializers.ImageField(required=False)

    class Meta:
        model = User
        fields = ('id', 'email', 'password', 'username', 'role', 'image')
        extra_kwargs = {'password': {'write_only': True}}

    def create(self, validated_data):
        role = validated_data.pop('role', 'user')
        image = validated_data.pop('image', None)
        user = User.objects.create_user(role=role, **validated_data)
        if image:
            user.image = image
            user.save()
        return user


# ==================== NOUVEAUX SERIALIZERS POUR RESET PASSWORD ====================

class PasswordResetRequestSerializer(serializers.Serializer):
    """
    Serializer pour la demande de réinitialisation de mot de passe
    """
    email = serializers.EmailField(required=True)
    
    def validate_email(self, value):
        """
        Valide l'email mais ne révèle pas si l'utilisateur existe
        (sécurité : évite l'énumération des emails)
        """
        value = value.lower().strip()
        # On ne lève pas d'erreur même si l'email n'existe pas
        return value


class PasswordResetConfirmSerializer(serializers.Serializer):
    """
    Serializer pour confirmer la réinitialisation avec le nouveau mot de passe
    """
    token = serializers.CharField(required=True)
    new_password = serializers.CharField(
        required=True,
        write_only=True,
        validators=[validate_password],
        style={'input_type': 'password'}
    )
    confirm_password = serializers.CharField(
        required=True,
        write_only=True,
        style={'input_type': 'password'}
    )
    
    def validate(self, attrs):
        """
        Validation globale : vérifier que les mots de passe correspondent
        et que le token est valide
        """
        # Vérifier que les mots de passe correspondent
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError({
                'confirm_password': 'Passwords do not match'
            })
        
        # Vérifier la validité du token
        try:
            reset_token = PasswordResetToken.objects.get(token=attrs['token'])
            
            if not reset_token.is_valid():
                if reset_token.used:
                    raise serializers.ValidationError({
                        'token': 'This reset link has already been used. Please request a new one.'
                    })
                else:
                    raise serializers.ValidationError({
                        'token': 'This reset link has expired. Please request a new one.'
                    })
            
            # Ajouter le token validé aux données
            attrs['reset_token'] = reset_token
            
        except PasswordResetToken.DoesNotExist:
            raise serializers.ValidationError({
                'token': 'Invalid reset token. Please request a new password reset.'
            })
        
        return attrs
    
    def save(self):
        """
        Réinitialiser le mot de passe et marquer le token comme utilisé
        """
        reset_token = self.validated_data['reset_token']
        new_password = self.validated_data['new_password']
        
        # Mettre à jour le mot de passe
        user = reset_token.user
        user.set_password(new_password)
        user.save()
        
        # Marquer le token comme utilisé
        reset_token.mark_as_used()
        
        return user


class UserDetailSerializer(serializers.ModelSerializer):
    """
    Serializer pour afficher les détails d'un utilisateur
    """
    image_url = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = ('id', 'email', 'username', 'role', 'birthday', 'image', 'image_url')
        read_only_fields = ('id', 'email')
    
    def get_image_url(self, obj):
        if obj.image:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.image.url)
            return obj.image.url
        return None