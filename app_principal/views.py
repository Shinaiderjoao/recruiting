from django.shortcuts import render, redirect
from django.contrib.auth import login as auth_login, authenticate, logout as auth_logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from .models import UserProfile, Essay
import json
from django.http import JsonResponse
from django.utils import timezone



def landpage(request):
    return render(request, 'landpage.html')


def login_view(request):
    """Login view for user authentication"""
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '').strip()
        
        if not email or not password:
            messages.error(request, 'Email e senha são obrigatórios.')
            return redirect('landpage')
        
        # Try to authenticate using provided email (could be username or email)
        user = authenticate(request, username=email, password=password)
        if user is None:
            # If not found, try find by email and authenticate with that username (case-insensitive)
            try:
                user_obj = User.objects.get(email__iexact=email)
                user = authenticate(request, username=user_obj.username, password=password)
            except User.DoesNotExist:
                user = None

        if user is not None:
            auth_login(request, user)
            messages.success(request, 'Login realizado com sucesso!')
            return redirect('user_dashboard')
        else:
            messages.error(request, 'Email ou senha incorretos.')
            return redirect('landpage')
    
    return redirect('landpage')


@require_http_methods(["POST"])
def logout_view(request):
    """Log out the current user and redirect to the landpage."""
    auth_logout(request)
    messages.success(request, 'Você saiu com sucesso.')
    return redirect('landpage')


def signup(request):
    """
    Fallback signup view used by the modal when django-allauth is not available.
    It creates a Django User (username set to email) and logs them in.
    """
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        # accept password or password1/password2 from form
        password1 = request.POST.get('password1') or request.POST.get('password')
        password2 = request.POST.get('password2') or request.POST.get('password')

        if not email or not password1 or not password2:
            messages.error(request, 'Email e senha são obrigatórios.')
            return redirect('landpage')

        if password1 != password2:
            messages.error(request, 'As senhas não coincidem.')
            return redirect('landpage')

        password = password1

        # split full name into first/last
        first_name = ''
        last_name = ''
        if full_name:
            parts = full_name.split()
            first_name = parts[0]
            last_name = ' '.join(parts[1:]) if len(parts) > 1 else ''

        # use email as username (ensure uniqueness)
        username = email
        if User.objects.filter(username=username).exists():
            messages.error(request, 'Já existe uma conta com este email.')
            return redirect('landpage')

        user = User.objects.create_user(username=username, email=email, password=password,
                                        first_name=first_name, last_name=last_name)
        user.save()

        # Determine role from form, default to 'student'
        role = request.POST.get('role', 'student').strip().lower()
        if role not in ('student', 'teacher'):
            role = 'student'

        UserProfile.objects.create(user=user, role=role)

        # authenticate and login
        user = authenticate(request, username=username, password=password)
        if user:
            auth_login(request, user)
            role_label = 'Professor' if role == 'teacher' else 'Aluno'
            messages.success(request, f'Conta criada com sucesso como {role_label}.')
            return redirect('user_dashboard')
        else:
            messages.error(request, 'Erro ao autenticar após cadastro.')
            return redirect('landpage')

    return redirect('landpage')


@login_required
def user_dashboard(request):
    """User dashboard for both students and professors"""
    # Ensure user has a profile, create if doesn't exist
    profile, created = UserProfile.objects.get_or_create(user=request.user)
    
    context = {
        'user_role': profile.role,
        'is_student': profile.role == 'student',
        'is_teacher': profile.role == 'teacher',
    }
    
    if profile.role == 'student':
        # Get student's own essays
        essays = Essay.objects.filter(student=request.user)
        context['essays'] = essays
    elif profile.role == 'teacher':
        # Get all student essays for teacher to evaluate
        essays = Essay.objects.exclude(student=request.user).select_related('student', 'evaluated_by')
        context['essays'] = essays
    
    return render(request, 'user.html', context)


@login_required
@require_http_methods(["POST"])
def submit_essay(request):
    """Handle essay submission from students"""
    profile = UserProfile.objects.get(user=request.user)
    if profile.role != 'student':
        return JsonResponse({'error': 'Only students can submit essays'}, status=403)
    
    title = request.POST.get('title', '').strip()
    content = request.POST.get('content', '').strip()
    
    if not title or not content:
        messages.error(request, 'Título e conteúdo são obrigatórios.')
        return redirect('user_dashboard')
    
    essay = Essay.objects.create(
        student=request.user,
        title=title,
        content=content,
        status='submitted'
    )
    
    messages.success(request, 'Redação enviada com sucesso!')
    return redirect('user_dashboard')


@login_required
@require_http_methods(["POST"])
def evaluate_essay(request, essay_id):
    """Handle essay evaluation from teachers"""
    profile = UserProfile.objects.get(user=request.user)
    if profile.role != 'teacher':
        return JsonResponse({'error': 'Only teachers can evaluate essays'}, status=403)
    
    try:
        essay = Essay.objects.get(id=essay_id)
    except Essay.DoesNotExist:
        return JsonResponse({'error': 'Essay not found'}, status=404)
    
    score = request.POST.get('score')
    feedback = request.POST.get('feedback', '').strip()
    
    try:
        score = int(score)
        if not (0 <= score <= 1000):
            return JsonResponse({'error': 'Score must be between 0 and 1000'}, status=400)
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Invalid score'}, status=400)
    
    essay.score = score
    essay.feedback = feedback
    essay.status = 'evaluated'
    essay.evaluated_by = request.user
    essay.evaluated_at = timezone.now()
    essay.save()
    
    messages.success(request, f'Redação "{essay.title}" avaliada com sucesso!')
    return redirect('user_dashboard')
