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