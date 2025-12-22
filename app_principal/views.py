from django.shortcuts import render, redirect
from django.contrib.auth import login as auth_login, authenticate, logout as auth_logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.http import Http404
from functools import wraps
from .models import UserProfile, Essay, Message
import json
from django.http import JsonResponse
from django.utils import timezone
from django.db.models import Count, Q
from django.core.paginator import Paginator
from datetime import datetime, timedelta
from collections import defaultdict


def login_required_404(view_func):
    """
    Decorator that returns 404 page instead of redirecting to login
    when user is not authenticated. Works even with DEBUG=True.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            # Render 404 template directly instead of raising Http404
            # This ensures it works even when DEBUG=True
            return render(request, '404.html', status=404)
        return view_func(request, *args, **kwargs)
    return _wrapped_view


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


@login_required_404
def user_dashboard(request):
    """User dashboard for both students and professors"""
    # Ensure user has a profile, create if doesn't exist
    profile, created = UserProfile.objects.get_or_create(user=request.user)

    # Students now use dedicated pages (no Alpine view switching on a single template)
    if profile.role == 'student':
        return redirect('student_dashboard')
    
    # Check if this is an HTMX request for filtering essays
    # HTMX sends 'HX-Request' header with value 'true'
    is_htmx = request.headers.get('HX-Request', '').lower() == 'true' or request.META.get('HTTP_HX_REQUEST', '').lower() == 'true'
    
    context = {
        'user_role': profile.role,
        'is_student': profile.role == 'student',
        'is_teacher': profile.role == 'teacher',
    }
    
    if profile.role == 'student':
        # Dados para o gráfico de redações enviadas por dia (últimos 30 dias)
        student_essays = Essay.objects.filter(student=request.user)
        
        # Agrupar por dia
        chart_data = defaultdict(int)
        today = timezone.now().date()
        for i in range(30):
            date = today - timedelta(days=i)
            chart_data[date.strftime('%d/%m')] = 0
        
        for essay in student_essays:
            if essay.created_at:
                date_key = essay.created_at.date().strftime('%d/%m')
                chart_data[date_key] += 1
        
        # Ordenar por data
        sorted_dates = sorted(chart_data.keys(), key=lambda x: datetime.strptime(x, '%d/%m'))
        context['chart_labels'] = json.dumps(sorted_dates)
        context['chart_data'] = json.dumps([chart_data[date] for date in sorted_dates])
        context['total_essays'] = student_essays.count()
        
        # Filtros e paginação para redações do aluno
        search_query = request.GET.get('search', '').strip()
        status_filter = request.GET.get('status', 'all')  # Por padrão, mostrar todas
        
        # Query base
        essays_query = Essay.objects.filter(student=request.user)
        
        # Aplicar filtro de status
        if status_filter == 'pending':
            essays_query = essays_query.filter(status__in=['submitted', 'pending'])
        elif status_filter == 'evaluated':
            essays_query = essays_query.filter(status='evaluated')
        elif status_filter == 'deleted':
            essays_query = essays_query.filter(status='deleted')
        # Se for 'all', não filtra por status (mas exclui deletadas por padrão)
        
        # Por padrão, excluir redações deletadas (a menos que o filtro seja 'deleted' ou 'all')
        if status_filter not in ['deleted', 'all']:
            essays_query = essays_query.exclude(status='deleted')
        
        # Aplicar filtro de busca por título
        if search_query:
            essays_query = essays_query.filter(title__icontains=search_query)
        
        # Paginação
        paginator = Paginator(essays_query, 10)
        page_number = request.GET.get('page', 1)
        page_obj = paginator.get_page(page_number)
        
        context['essays'] = page_obj
        context['search_query'] = search_query
        context['status_filter'] = status_filter
        context['page_obj'] = page_obj
        
        # If HTMX request, return only the essays list
        if is_htmx:
            return render(request, 'partials/student_essays_list.html', context)
    elif profile.role == 'teacher':
        # Dados para o gráfico de redações corrigidas por dia (últimos 30 dias)
        evaluated_essays = Essay.objects.filter(
            status='evaluated',
            evaluated_by=request.user
        ).exclude(evaluated_at__isnull=True)
        
        # Agrupar por dia
        chart_data = defaultdict(int)
        today = timezone.now().date()
        for i in range(30):
            date = today - timedelta(days=i)
            chart_data[date.strftime('%d/%m')] = 0
        
        for essay in evaluated_essays:
            if essay.evaluated_at:
                date_key = essay.evaluated_at.date().strftime('%d/%m')
                chart_data[date_key] += 1
        
        # Ordenar por data
        sorted_dates = sorted(chart_data.keys(), key=lambda x: datetime.strptime(x, '%d/%m'))
        context['chart_labels'] = json.dumps(sorted_dates)
        context['chart_data'] = json.dumps([chart_data[date] for date in sorted_dates])
        context['total_evaluated'] = evaluated_essays.count()
        
        # Filtros e paginação para redações
        search_query = request.GET.get('search', '').strip()
        status_filter = request.GET.get('status', 'pending')  # Por padrão, mostrar apenas pendentes
        
        # Query base
        essays_query = Essay.objects.exclude(student=request.user).select_related('student', 'evaluated_by')
        
        # Aplicar filtro de status
        if status_filter == 'pending':
            essays_query = essays_query.filter(status__in=['submitted', 'pending'])
        elif status_filter == 'evaluated':
            essays_query = essays_query.filter(status='evaluated')
        elif status_filter == 'deleted':
            essays_query = essays_query.filter(status='deleted')
        # Se for 'all', não filtra por status (mas exclui deletadas por padrão)
        
        # Por padrão, excluir redações deletadas (a menos que o filtro seja 'deleted' ou 'all')
        if status_filter not in ['deleted', 'all']:
            essays_query = essays_query.exclude(status='deleted')
        
        # Aplicar filtro de busca por título
        if search_query:
            essays_query = essays_query.filter(title__icontains=search_query)
        
        # Paginação
        paginator = Paginator(essays_query, 10)
        page_number = request.GET.get('page', 1)
        page_obj = paginator.get_page(page_number)
        
        context['essays'] = page_obj
        context['search_query'] = search_query
        context['status_filter'] = status_filter
        context['page_obj'] = page_obj
        
        # If HTMX request, return only the essays list
        if is_htmx:
            return render(request, 'partials/teacher_essays_list.html', context)
    
    return render(request, 'user.html', context)


@login_required_404
def student_dashboard(request):
    """Student dashboard page (separate template/page)."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if profile.role != 'student':
        return redirect('user_dashboard')

    student_essays = Essay.objects.filter(student=request.user)

    # Chart data: essays per day (last 30 days)
    chart_data = defaultdict(int)
    today = timezone.now().date()
    for i in range(30):
        date = today - timedelta(days=i)
        chart_data[date.strftime('%d/%m')] = 0

    for essay in student_essays:
        if essay.created_at:
            date_key = essay.created_at.date().strftime('%d/%m')
            chart_data[date_key] += 1

    sorted_dates = sorted(chart_data.keys(), key=lambda x: datetime.strptime(x, '%d/%m'))

    context = {
        'user_role': profile.role,
        'is_student': True,
        'is_teacher': False,
        'nav_links': True,
        'active_page': 'student_dashboard',
        'chart_labels': json.dumps(sorted_dates),
        'chart_data': json.dumps([chart_data[date] for date in sorted_dates]),
        'total_essays': student_essays.count(),
    }
    return render(request, 'student/dashboard.html', context)


@login_required_404
def student_essays(request):
    """Student essays list page (separate template/page)."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if profile.role != 'student':
        return redirect('user_dashboard')

    search_query = request.GET.get('search', '').strip()
    status_filter = request.GET.get('status', 'all')

    essays_query = Essay.objects.filter(student=request.user)

    if status_filter == 'pending':
        essays_query = essays_query.filter(status__in=['submitted', 'pending'])
    elif status_filter == 'evaluated':
        essays_query = essays_query.filter(status='evaluated')
    elif status_filter == 'deleted':
        essays_query = essays_query.filter(status='deleted')

    # By default, hide deleted unless explicitly requested
    if status_filter not in ['deleted', 'all']:
        essays_query = essays_query.exclude(status='deleted')

    if search_query:
        essays_query = essays_query.filter(title__icontains=search_query)

    paginator = Paginator(essays_query, 10)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    context = {
        'user_role': profile.role,
        'is_student': True,
        'is_teacher': False,
        'nav_links': True,
        'active_page': 'student_essays',
        'search_query': search_query,
        'status_filter': status_filter,
        'page_obj': page_obj,
        'essays': page_obj,
    }
    return render(request, 'student/essays.html', context)


@login_required_404
def student_submit(request):
    """Student submit essay page (separate template/page)."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if profile.role != 'student':
        return redirect('user_dashboard')

    context = {
        'user_role': profile.role,
        'is_student': True,
        'is_teacher': False,
        'nav_links': True,
        'active_page': 'student_submit',
    }
    return render(request, 'student/submit.html', context)


@login_required_404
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


@login_required_404
@require_http_methods(["POST"])
def evaluate_essay(request, essay_id):
    """Handle essay evaluation from teachers (both new evaluations and updates)"""
    profile = UserProfile.objects.get(user=request.user)
    if profile.role != 'teacher':
        return JsonResponse({'error': 'Only teachers can evaluate essays'}, status=403)
    
    try:
        essay = Essay.objects.get(id=essay_id)
    except Essay.DoesNotExist:
        return JsonResponse({'error': 'Essay not found'}, status=404)
    
    score = request.POST.get('score')
    feedback = request.POST.get('feedback', '').strip()
    corrected_content = request.POST.get('corrected_content', '').strip()
    
    # Processar nota
    try:
        if score:
            score = int(score)
        else:
            # Se não foi fornecida e já existe uma avaliação, manter a nota existente
            score = essay.score if essay.score is not None else 500
    except (TypeError, ValueError):
        # Se houver erro, usar a nota existente ou padrão
        score = essay.score if essay.score is not None else 500
    
    # Validar nota
    if not (0 <= score <= 1000):
        return JsonResponse({'error': 'Score must be between 0 and 1000'}, status=400)
    
    # Verificar se é uma nova avaliação ou atualização
    is_new_evaluation = essay.status != 'evaluated' or not essay.evaluated_by
    
    essay.score = score
    essay.feedback = feedback
    essay.corrected_content = corrected_content
    essay.status = 'evaluated'
    
    # Se é uma nova avaliação, definir avaliador e data
    if is_new_evaluation:
        essay.evaluated_by = request.user
        essay.evaluated_at = timezone.now()
    
    essay.save()
    
    if is_new_evaluation:
        messages.success(request, f'Redação "{essay.title}" avaliada com sucesso!')
    else:
        messages.success(request, f'Redação "{essay.title}" atualizada com sucesso!')
    
    return redirect('user_dashboard')


@login_required_404
def messages_view(request):
    """Chat view for teachers and students"""
    profile, created = UserProfile.objects.get_or_create(user=request.user)
    
    # Obter o usuário da conversa (se especificado)
    other_user_id = request.GET.get('user', None)
    other_user = None
    
    if other_user_id:
        try:
            other_user = User.objects.get(id=other_user_id)
            # Verificar se pode conversar com este usuário
            if profile.role == 'student':
                # Aluno só pode conversar com professores
                if not other_user.profile.role == 'teacher':
                    other_user = None
            elif profile.role == 'teacher':
                # Professor pode conversar com alunos
                if not other_user.profile.role == 'student':
                    other_user = None
        except User.DoesNotExist:
            other_user = None
    
    # Obter lista de conversas
    if profile.role == 'student':
        # Aluno vê conversas com professores que avaliaram suas redações
        teachers = User.objects.filter(
            profile__role='teacher',
            evaluated_essays__student=request.user
        ).distinct()
        conversations = teachers
    else:
        # Professor vê conversas com alunos que têm redações
        students = User.objects.filter(
            profile__role='student',
            essays__isnull=False
        ).distinct()
        conversations = students
    
    # Obter mensagens se houver outro usuário selecionado
    messages_list = []
    if other_user:
        messages_list = Message.objects.filter(
            (Q(sender=request.user) & Q(recipient=other_user)) |
            (Q(sender=other_user) & Q(recipient=request.user))
        ).order_by('created_at')
        
        # Marcar mensagens recebidas como lidas
        Message.objects.filter(
            sender=other_user,
            recipient=request.user,
            is_read=False
        ).update(is_read=True, read_at=timezone.now())
    
    context = {
        'is_student': profile.role == 'student',
        'is_teacher': profile.role == 'teacher',
        'other_user': other_user,
        'messages': messages_list,
        'conversations': conversations,
    }
    
    return render(request, 'mensage.html', context)


@login_required_404
@require_http_methods(["POST"])
def send_message(request):
    """Send a message"""
    recipient_id = request.POST.get('recipient_id')
    content = request.POST.get('content', '').strip()
    
    if not recipient_id or not content:
        return JsonResponse({'error': 'Recipient and content are required'}, status=400)
    
    try:
        recipient = User.objects.get(id=recipient_id)
    except User.DoesNotExist:
        return JsonResponse({'error': 'Recipient not found'}, status=404)
    
    # Verificar permissões
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    recipient_profile, _ = UserProfile.objects.get_or_create(user=recipient)
    
    if profile.role == 'student' and recipient_profile.role != 'teacher':
        return JsonResponse({'error': 'Students can only message teachers'}, status=403)
    if profile.role == 'teacher' and recipient_profile.role != 'student':
        return JsonResponse({'error': 'Teachers can only message students'}, status=403)
    
    message = Message.objects.create(
        sender=request.user,
        recipient=recipient,
        content=content
    )
    
    # Retornar HTML da mensagem para HTMX
    return render(request, 'partials/message_item.html', {
        'message': message,
        'current_user': request.user
    })



@login_required_404
def get_messages(request, user_id=None):
    """Get messages for a conversation (HTMX endpoint)"""

    user_id = request.GET.get('user_id') or user_id

    if not user_id:
        return JsonResponse({'error': 'User ID is required'}, status=400)

    try:
        other_user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return JsonResponse({'error': 'User not found'}, status=404)

    messages_list = Message.objects.filter(
        (Q(sender=request.user) & Q(recipient=other_user)) |
        (Q(sender=other_user) & Q(recipient=request.user))
    ).order_by('created_at')

    # Marcar mensagens recebidas como lidas
    Message.objects.filter(
        sender=other_user,
        recipient=request.user,
        is_read=False
    ).update(is_read=True, read_at=timezone.now())

    return render(request, 'partials/messages_list.html', {
        'messages': messages_list,
        'current_user': request.user,
        'other_user': other_user
    })


@login_required_404
@require_http_methods(["POST"])
def delete_essay(request, essay_id):
    """Soft delete an essay (change status to deleted)"""
    try:
        essay = Essay.objects.get(id=essay_id)
    except Essay.DoesNotExist:
        return JsonResponse({'error': 'Essay not found'}, status=404)
    
    # Verificar permissões: apenas o aluno dono ou um professor pode excluir
    profile = UserProfile.objects.get(user=request.user)
    
    if profile.role == 'student':
        # Aluno só pode excluir suas próprias redações
        if essay.student != request.user:
            return JsonResponse({'error': 'You can only delete your own essays'}, status=403)
    elif profile.role == 'teacher':
        # Professor pode excluir qualquer redação
        pass
    else:
        return JsonResponse({'error': 'Invalid role'}, status=403)
    
    # Soft delete: apenas mudar o status
    essay.status = 'deleted'
    essay.save()
    
    messages.success(request, f'Redação "{essay.title}" excluída com sucesso!')
    return redirect('user_dashboard')


def custom_404_view(request, exception=None):
    """Custom 404 error page view"""
    return render(request, '404.html', status=404)

