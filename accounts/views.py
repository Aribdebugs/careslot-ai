"""Authentication and profile API (FR-01, FR-02).

| Method | URL                          | Who            |
|--------|------------------------------|----------------|
| GET    | /api/auth/csrf/              | anyone         |
| POST   | /api/auth/register/          | anyone         |
| POST   | /api/auth/login/             | anyone         |
| POST   | /api/auth/logout/            | anyone         |
| GET    | /api/auth/me/                | signed in      |
| PATCH  | /api/auth/me/                | signed in      |
| POST   | /api/auth/change-password/   | signed in      |
"""
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.hashers import make_password
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import User
from .serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .utils import home_url_for


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Sets the ``csrftoken`` cookie the JavaScript frontend sends back on POST requests."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"detail": "CSRF cookie set."})


# DRF checks CSRF only for users who are already signed in. Registration and
# login are done by anonymous users, so they are protected explicitly
# (prevents "login CSRF", where another site signs a visitor into an account).
@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    """Patient self-registration (FR-01.01). Returns 201 on success."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {"detail": "Account created. You can now sign in.", "user": UserSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    """Signs a user in with email and password (FR-01.02, FR-01.05).

    * 401 - wrong email or password
    * 403 - account deactivated
    * 200 - session created; response includes the user and the page to open
    """

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        password = serializer.validated_data["password"]

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            make_password(password)  # spend the same time as a real check (hides which emails exist)
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)
        if not user.check_password(password):
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)
        if not user.is_active:
            return Response(
                {"detail": "Your account is deactivated. Please contact the clinic."},
                status=status.HTTP_403_FORBIDDEN,
            )

        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return Response({"user": UserSerializer(user).data, "redirect_to": home_url_for(user)})


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """View (GET) or update (PATCH) the signed-in user's profile (FR-02)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = ProfileUpdateSerializer(data=request.data, context={"user": request.user})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data)


class ChangePasswordView(APIView):
    """Change password; also clears the 'must change password' flag for new doctors."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"user": request.user})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        update_session_auth_hash(request, user)  # keep the user signed in
        return Response({"detail": "Password changed.", "redirect_to": home_url_for(user)})
