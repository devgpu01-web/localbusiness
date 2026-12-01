from django.contrib.auth.views import LoginView
from django.contrib.auth.models import User
from django.core.cache import cache
from django.shortcuts import redirect

class LimitedLoginView(LoginView):
    """Locks a username+IP for 15 minutes after 5 wrong passwords."""
    def dispatch(self, request, *a, **k):
        if not User.objects.exists(): return redirect("setup")
        return super().dispatch(request, *a, **k)
    def _key(self): return "login:%s:%s" % (self.request.META.get("REMOTE_ADDR"), self.request.POST.get("username", "").lower())
    def post(self, request, *a, **k):
        if cache.get(self._key(), 0) >= 5:
            form = self.get_form(); form.add_error(None, "Too many attempts. Wait 15 minutes and try again.")
            return self.render_to_response(self.get_context_data(form=form))
        return super().post(request, *a, **k)
    def form_invalid(self, form):
        k = self._key(); cache.set(k, cache.get(k, 0) + 1, 900); return super().form_invalid(form)
    def form_valid(self, form):
        cache.delete(self._key()); return super().form_valid(form)
