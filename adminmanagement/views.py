from rest_framework import viewsets, status
from rest_framework.response import Response
from knox.auth import TokenAuthentication
from django.contrib.auth import get_user_model
from .permissions import IsCustomAdmin

User = get_user_model()


class AdminUserViewSet(viewsets.ViewSet):
    """
    ViewSet pour la gestion complète des utilisateurs par l'admin.
    - list : liste des utilisateurs
    - retrieve : détail d’un utilisateur
    - create : ajouter un utilisateur avec image
    - update : modifier infos, image ou mot de passe
    - partial_update : activer/désactiver
    - destroy : supprimer un utilisateur
    """

    authentication_classes = [TokenAuthentication]
    permission_classes = [IsCustomAdmin]

    # 🔹 Lister tous les utilisateurs
    def list(self, request):
        users = User.objects.all()
        data = [{
            "id": u.id,
            "email": u.email,
            "username": u.username,
            "role": u.role,
            "is_active": u.is_active,
            "image": request.build_absolute_uri(u.image.url) if u.image else None
        } for u in users]
        return Response(data)

    # 🔹 Afficher le détail d’un utilisateur
    def retrieve(self, request, pk=None):
        try:
            user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response({"error": "Utilisateur non trouvé"}, status=status.HTTP_404_NOT_FOUND)

        data = {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "role": user.role,
            "is_active": user.is_active,
            "image": request.build_absolute_uri(user.image.url) if user.image else None
        }
        return Response(data)

    # 🔹 Ajouter un utilisateur (avec image)
    def create(self, request):
        email = request.data.get("email")
        password = request.data.get("password")
        username = request.data.get("username")
        role = request.data.get("role", "user")
        image = request.FILES.get("image")

        if not email or not password:
            return Response({"error": "Email et mot de passe sont requis"}, status=status.HTTP_400_BAD_REQUEST)

        if role not in ["admin", "user"]:
            return Response({"error": "Le rôle doit être 'admin' ou 'user'"}, status=status.HTTP_400_BAD_REQUEST)

        if User.objects.filter(email=email).exists():
            return Response({"error": "Cet email est déjà utilisé"}, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.create_user(
            email=email,
            password=password,
            username=username,
            role=role
        )

        if image:
            user.image = image

        user.save()

        return Response({
            "message": "Utilisateur ajouté avec succès",
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "role": user.role,
            "is_active": user.is_active,
            "image": request.build_absolute_uri(user.image.url) if user.image else None
        }, status=status.HTTP_201_CREATED)

    # 🔹 Modifier un utilisateur (infos + image + mot de passe)
    def update(self, request, pk=None):
        try:
            user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response({"error": "Utilisateur non trouvé"}, status=status.HTTP_404_NOT_FOUND)

        user.username = request.data.get("username", user.username)
        user.email = request.data.get("email", user.email)
        user.role = request.data.get("role", user.role)

        # ✅ Conversion du champ is_active (string → bool)
        is_active = request.data.get("is_active")
        if is_active is not None:
            if str(is_active).lower() in ["true", "1", "yes"]:
                user.is_active = True
            elif str(is_active).lower() in ["false", "0", "no"]:
                user.is_active = False

        # ✅ Changement du mot de passe (si fourni)
        password = request.data.get("password")
        if password:
            user.set_password(password)

        # ✅ Mise à jour de l’image
        image = request.FILES.get("image")
        if image:
            user.image = image

        user.save()

        data = {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "role": user.role,
            "is_active": user.is_active,
            "image": request.build_absolute_uri(user.image.url) if user.image else None
        }
        return Response(data)

    # 🔹 Activer / Désactiver un utilisateur
    def partial_update(self, request, pk=None):
        try:
            user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response({"error": "Utilisateur non trouvé"}, status=status.HTTP_404_NOT_FOUND)

        is_active = request.data.get("is_active")
        if is_active is None:
            return Response({"error": "Champ 'is_active' requis"}, status=status.HTTP_400_BAD_REQUEST)

        if str(is_active).lower() in ["true", "1", "yes"]:
            user.is_active = True
        elif str(is_active).lower() in ["false", "0", "no"]:
            user.is_active = False

        user.save()

        return Response({
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "role": user.role,
            "is_active": user.is_active,
            "image": request.build_absolute_uri(user.image.url) if user.image else None
        })

    # 🔹 Supprimer un utilisateur
    def destroy(self, request, pk=None):
        try:
            user = User.objects.get(pk=pk)
            user.delete()
            return Response({"message": "Utilisateur supprimé avec succès"})
        except User.DoesNotExist:
            return Response({"error": "Utilisateur non trouvé"}, status=status.HTTP_404_NOT_FOUND)
