"""demo URL Configuration
The `urlpatterns` list routes URLs to views. 
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  url(r'^$', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  url(r'^$', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.conf.urls import url, include
    2. Add a URL to urlpatterns:  url(r'^blog/', include('blog.urls'))
"""
from django.conf.urls import include
from django.urls import re_path, path
from django.contrib import admin
import juntagrico

urlpatterns = [
    re_path(r'^admin/', admin.site.urls),
    re_path(r'^api/hueblikum/', include('huebhof_hueblikum.urls')),
    re_path(r'^', include('huebhof_patenschaften.urls')),
    re_path(r'^', include('huebhof_patenschaften_billing.urls')),
    re_path(r'^', include('juntagrico.urls')),
    re_path(r'^impersonate/', include('impersonate.urls')),
    re_path(r'^',include('juntagrico_billing.urls')),
    path('pulse/',include('juntagrico_pulse.urls')),
]
