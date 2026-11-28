from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.timezone import now


class CustomUser(AbstractUser):
    ROLE_CHOICES = (
        ('Teacher', 'Teacher'),
        ('Student', 'Student'),
        ('Admin', 'Admin'),
        ('Principal', 'Principal'),
    )

    USER_TYPE_CHOICES = (
        ('teacher', 'Teacher'),
        ('student', 'Student'),
        ('principal', 'Principal'),
        ('admin', 'Admin'),
    )

    is_teacher = models.BooleanField(default=False)
    is_student = models.BooleanField(default=False)
    is_approved = models.BooleanField(default=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='Student')
    user_type = models.CharField(max_length=20, choices=USER_TYPE_CHOICES, default='student')
    department = models.CharField(max_length=120, blank=True, default='')
    student_id = models.CharField(max_length=60, blank=True, null=True, unique=True)
    semester = models.CharField(max_length=40, blank=True, default='')
    employee_id = models.CharField(max_length=60, blank=True, null=True, unique=True)
    designation = models.CharField(max_length=100, blank=True, default='')
    last_seen = models.DateTimeField(default=now)

    def save(self, *args, **kwargs):
        # Superusers are always Principal / Institutional Administrators
        if self.is_superuser:
            self.role = 'Principal'
            self.user_type = 'principal'
            self.is_teacher = False
            self.is_student = False
        elif self.role:
            r = self.role.strip().capitalize()
            if r == 'Teacher':
                self.role = 'Teacher'
                self.user_type = 'teacher'
                self.is_teacher = True
                self.is_student = False
            elif r in ('Principal', 'Admin'):
                self.role = 'Principal'
                self.user_type = 'principal'
                self.is_teacher = False
                self.is_student = False
            else:
                self.role = 'Student'
                self.user_type = 'student'
                self.is_student = True
                self.is_teacher = False
        elif self.user_type:
            ut = self.user_type.lower()
            if ut == 'teacher':
                self.role = 'Teacher'
                self.is_teacher = True
                self.is_student = False
            elif ut in ('principal', 'admin'):
                self.role = 'Principal'
                self.user_type = 'principal'
                self.is_teacher = False
                self.is_student = False
            else:
                self.role = 'Student'
                self.user_type = 'student'
                self.is_student = True
                self.is_teacher = False
        super().save(*args, **kwargs)

    @property
    def is_principal_role(self):
        return (
            self.is_superuser
            or self.role in ('Principal', 'Admin')
            or self.user_type in ('principal', 'admin')
        )

    @property
    def is_teacher_role(self):
        if self.is_principal_role:
            return False
        return self.role == 'Teacher' or self.user_type == 'teacher' or self.is_teacher

    @property
    def is_student_role(self):
        return not self.is_principal_role and not self.is_teacher_role

    @property
    def effective_role(self):
        if self.is_principal_role:
            return 'Principal'
        if self.is_teacher_role:
            return 'Teacher'
        return 'Student'

    def __str__(self):
        return f"{self.username} ({self.effective_role})"
