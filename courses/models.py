from django.db import models
from django.conf import settings


class Course(models.Model):
    course_name = models.CharField(max_length=200)
    course_code = models.CharField(max_length=40, blank=True, default='')
    description = models.TextField(blank=True, default='')
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='taught_courses'
    )
    class_name = models.CharField(max_length=100)
    semester = models.CharField(max_length=40, blank=True, default='')
    academic_year = models.CharField(max_length=30, blank=True, default='')
    total_planned_lectures = models.IntegerField(default=0)
    allow_self_enrollment = models.BooleanField(default=True)

    def __str__(self):
        return self.course_name

    def get_enrolled_students_count(self):
        return self.enrollments.count()

    def get_total_topics(self):
        total = 0
        for unit in self.units.all():
            total += unit.topics.count()
        return total

    def get_completed_topics_count(self):
        completed = 0
        for unit in self.units.all():
            completed += unit.topics.filter(is_completed=True).count()
        return completed

    def get_pending_topics_count(self):
        return self.get_total_topics() - self.get_completed_topics_count()

    def get_completion_percentage(self):
        total = self.get_total_topics()
        if total == 0:
            return 0
        completed = self.get_completed_topics_count()
        return int((completed / total) * 100)

    def is_behind_schedule(self):
        return self.get_completion_percentage() < 50


class Unit(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='units'
    )
    unit_name = models.CharField(max_length=200)
    planned_lectures = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.course.course_name} - {self.unit_name}"

    def get_completion_percentage(self):
        total = self.topics.count()
        if total == 0:
            return 0
        completed = self.topics.filter(is_completed=True).count()
        return int((completed / total) * 100)


class Topic(models.Model):
    unit = models.ForeignKey(
        Unit,
        on_delete=models.CASCADE,
        related_name='topics'
    )
    topic_name = models.CharField(max_length=200)
    planned_lectures = models.FloatField(default=0)
    planned_start_date = models.DateField()
    planned_end_date = models.DateField()
    is_completed = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.unit.course.course_name} > {self.unit.unit_name} > {self.topic_name}"


class Enrollment(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='enrollments'
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='enrollments'
    )

    class Meta:
        unique_together = ('student', 'course')

    def __str__(self):
        return f"{self.student.username} - {self.course.course_name}"

    def get_completion_percentage(self):
        return self.course.get_completion_percentage()


class CourseResource(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='resources'
    )
    unit = models.ForeignKey(
        Unit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resources'
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='uploaded_resources'
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='')
    file = models.FileField(upload_to='course_resources/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.course.course_name} - {self.title}"

    @property
    def filename(self):
        import os
        return os.path.basename(self.file.name) if self.file else ''

    @property
    def is_pdf(self):
        return self.filename.lower().endswith('.pdf')


class CourseVideo(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='videos'
    )
    unit = models.ForeignKey(
        Unit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='videos'
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='uploaded_videos'
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='')
    video_file = models.FileField(upload_to='course_videos/', blank=True, null=True)
    video_url = models.URLField(blank=True, default='')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.course.course_name} - {self.title}"


class CourseQuiz(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='quizzes'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_quizzes'
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='')
    quiz_date = models.DateField()
    max_marks = models.FloatField(default=100.0)
    quiz_link = models.URLField(blank=True, default='')
    attachment = models.FileField(upload_to='course_quizzes/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-quiz_date', '-id']

    def __str__(self):
        return f"{self.course.course_name} - {self.title}"


class QuizResult(models.Model):
    quiz = models.ForeignKey(
        CourseQuiz,
        on_delete=models.CASCADE,
        related_name='results'
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='quiz_results'
    )
    marks_obtained = models.FloatField()
    remarks = models.CharField(max_length=255, blank=True, default='')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('quiz', 'student')
        ordering = ['-marks_obtained']

    def __str__(self):
        return f"{self.student.username} - {self.quiz.title}: {self.marks_obtained}"

    @property
    def percentage(self):
        if self.quiz.max_marks <= 0:
            return 0
        return round((self.marks_obtained / self.quiz.max_marks) * 100, 1)


class QuizQuestion(models.Model):
    OPTION_CHOICES = [
        ('A', 'Option A'),
        ('B', 'Option B'),
        ('C', 'Option C'),
        ('D', 'Option D'),
    ]

    quiz = models.ForeignKey(
        CourseQuiz,
        on_delete=models.CASCADE,
        related_name='questions'
    )
    question_text = models.TextField()
    option_a = models.CharField(max_length=300)
    option_b = models.CharField(max_length=300)
    option_c = models.CharField(max_length=300)
    option_d = models.CharField(max_length=300)
    correct_option = models.CharField(max_length=1, choices=OPTION_CHOICES)
    marks = models.FloatField(default=1.0)
    explanation = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"{self.quiz.title} - {self.question_text[:50]}"