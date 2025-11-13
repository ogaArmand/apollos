from django.contrib.auth import authenticate
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework import serializers

class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        user = authenticate(username=data['username'], password=data['password'])
        if not user:
            raise serializers.ValidationError("Nom d'utilisateur ou mot de passe incorrect")
        if not user.is_active:
            raise serializers.ValidationError("Compte inactif")
        data['user'] = user
        return data



class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        # ajouter des infos utilisateur dans la réponse
        data['user'] = {
            'id': self.user.id,
            'username': self.user.get_username(),
            'email': getattr(self.user, 'email', None),
        }
        return data
