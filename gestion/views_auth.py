from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.urls import reverse_lazy
from django.views.generic import CreateView
from django.contrib import messages
from django.contrib.auth.views import LoginView

User = get_user_model()


from django.contrib.auth.views import LoginView
from security.forms import CustomUserCreationForm,CustomPasswordResetForm,CreateUserFromMembreForm

# class ConnexionView(LoginView):
#     template_name = "auth/login.html"
#     authentication_form = CustomAuthenticationForm

class RegisterForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("username", "email")  # ajoute "first_name", "last_name" si tu veux

class RegisterView(CreateView):
    form_class = CreateUserFromMembreForm
    template_name = "auth/register.html"
    success_url = reverse_lazy("login")   # ou reverse_lazy("dashboard") si tu as un tableau de bord

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Compte créé avec succès. Vous pouvez vous connecter.")
        # 👉 Optionnel : connecter automatiquement l'utilisateur après inscription
        # login(self.request, self.object)
        # return redirect(self.get_success_url())
        return response


from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.contrib.auth.views import LoginView
from django.urls import reverse_lazy

@method_decorator(ensure_csrf_cookie, name='dispatch')
class RememberLoginView(LoginView):
    template_name = "auth/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        nxt = self.get_redirect_url()
        if nxt:
            return nxt
        return reverse_lazy("dashboard_router")

    def form_valid(self, form):
        response = super().form_valid(form)
        if not self.request.POST.get("remember_me"):
            self.request.session.set_expiry(0)
        return response

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login as auth_login
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.utils.http import url_has_allowed_host_and_scheme
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import AuthenticationForm

@csrf_protect
@ensure_csrf_cookie
def login_view(request):
    next_url = request.GET.get('next') or request.POST.get('next') or '/'
    if request.user.is_authenticated:
        # si déjà connecté, redirige directement (sécurisé)
        if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
            return redirect(next_url)
        return redirect('dashboard_router')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            # récupère l'utilisateur validé par le form
            user = form.get_user()

            # login user
            auth_login(request, user)

            # rotate session id (prévenir session fixation)
            try:
                request.session.cycle_key()
            except Exception:
                # en dernier recours, flush + relogin (rare)
                request.session.flush()
                auth_login(request, user)

            # expiry session selon "remember_me"
            remember_me = request.POST.get('remember_me')
            if remember_me:
                request.session.set_expiry(settings.SESSION_COOKIE_AGE)
            else:
                request.session.set_expiry(0)

            # safe redirect
            if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect('dashboard_router')
        else:
            # erreurs de formulaire (identifiants invalides etc.)
            messages.error(request, "Identifiants invalides.")
    else:
        # GET -> instancie un form vide lié à request (pour placeholder/labels)
        form = AuthenticationForm(request)

    return render(request, 'auth/login.html', {
        'form': form,
        'next': next_url
    })


    
@method_decorator(ensure_csrf_cookie, name='dispatch')
class RememberLoginView_mobile(LoginView):
    template_name = "auth/login_mobile.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        nxt = self.get_redirect_url()
        if nxt:
            return nxt
        return reverse_lazy("dashboard_router")

    def form_valid(self, form):
        response = super().form_valid(form)
        if not self.request.POST.get("remember_me"):
            self.request.session.set_expiry(0)
        return response



