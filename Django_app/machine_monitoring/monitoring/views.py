from django.shortcuts import render

# Create your views here.


def monitoring(request):
    return render(request, "monitoring/monitoring.html")