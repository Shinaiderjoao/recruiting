from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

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
        ('deleted', 'Excluída'),
    ]
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='essays')
    title = models.CharField(max_length=255)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='submitted')
    score = models.IntegerField(null=True, blank=True)  # 0-1000
    feedback = models.TextField(blank=True, null=True)
    corrected_content = models.TextField(blank=True, null=True)  # Redação corrigida pelo professor
    evaluated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='evaluated_essays')
    evaluated_at = models.DateTimeField(null=True, blank=True)
    
    def __str__(self):
        return f"{self.title} - {self.student.get_full_name()}"
    
    class Meta:
        ordering = ['-created_at']


# Message model for chat between teacher and student
class Message(models.Model):
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages')
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_messages')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    
    def __str__(self):
        return f"{self.sender.username} -> {self.recipient.username}: {self.content[:50]}"
    
    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['sender', 'recipient', 'created_at']),
        ]
    
    def mark_as_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save()
