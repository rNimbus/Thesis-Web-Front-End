# ══════════════════════════════════════
#  readscore/urls.py  (project root)
# ══════════════════════════════════════
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/',      admin.site.urls),
    path('',            include('accounts.urls',    namespace='accounts')),
    path('classroom/',  include('classroom.urls',   namespace='classroom')),
    path('assessment/', include('assessment.urls',  namespace='assessment')),
    path('results/',    include('results.urls',     namespace='results')),
]


# ══════════════════════════════════════
#  accounts/urls.py
# ══════════════════════════════════════
from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('',          views.HomeView.as_view(),     name='home'),
    path('login/',    views.LoginView.as_view(),    name='login'),
    path('register/', views.RegisterView.as_view(), name='register'),
    path('logout/',   views.LogoutView.as_view(),   name='logout'),
]


# ══════════════════════════════════════
#  classroom/urls.py
# ══════════════════════════════════════
from django.urls import path
from . import views

app_name = 'classroom'

urlpatterns = [
    path('',       views.DashboardView.as_view(),      name='dashboard'),
    path('create/', views.CreateClassroomView.as_view(), name='create'),
    path('join/',   views.JoinClassroomView.as_view(),   name='join'),
]


# ══════════════════════════════════════
#  assessment/urls.py
# ══════════════════════════════════════
from django.urls import path
from . import views

app_name = 'assessment'

urlpatterns = [
    path('create/',               views.CreateAssessmentView.as_view(),  name='create'),
    path('<int:pk>/',             views.AssessmentDetailView.as_view(),  name='detail'),
    path('<int:pk>/read/',        views.ReadingPassageView.as_view(),    name='read'),
    path('<int:pk>/take/',        views.TakeAssessmentView.as_view(),    name='take'),
]


# ══════════════════════════════════════
#  results/urls.py
# ══════════════════════════════════════
from django.urls import path
from . import views

app_name = 'results'

urlpatterns = [
    path('<int:pk>/',                        views.ResultDetailView.as_view(),     name='detail'),
    path('classroom/<int:classroom_pk>/',    views.ClassroomResultsView.as_view(), name='classroom'),
]
