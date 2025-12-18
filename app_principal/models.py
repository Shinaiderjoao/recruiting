from django.db import models
from django.contrib.auth.models import User

# User profile to store user type (student or professor)
class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('student', 'Aluno'),
        ('teacher', 'Professor'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='student')
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} - {self.get_role_display()}"

# Essay submission model
class Essay(models.Model):
    STATUS_CHOICES = [
        ('submitted', 'Enviada'),
        ('evaluated', 'Avaliada'),
        ('pending', 'Pendente'),
    ]
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='essays')
    title = models.CharField(max_length=255)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='submitted')
    score = models.IntegerField(null=True, blank=True)  # 0-1000
    feedback = models.TextField(blank=True, null=True)
    evaluated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='evaluated_essays')
    evaluated_at = models.DateTimeField(null=True, blank=True)
    
    def __str__(self):
        return f"{self.title} - {self.student.get_full_name()}"
    
    class Meta:
        ordering = ['-created_at']
