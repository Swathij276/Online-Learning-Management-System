from django.contrib import admin
from .models import Course, Unit, Topic, Enrollment


class UnitInline(admin.TabularInline):
    model = Unit
    extra = 1


class TopicInline(admin.TabularInline):
    model = Topic
    extra = 1


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('course_name', 'teacher', 'class_name', 'total_planned_lectures', 'get_completion_percentage')
    search_fields = ('course_name', 'class_name', 'teacher__username')
    list_filter = ('class_name', 'teacher')
    inlines = [UnitInline]


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ('unit_name', 'course', 'planned_lectures', 'get_completion_percentage')
    search_fields = ('unit_name', 'course__course_name')
    list_filter = ('course',)
    inlines = [TopicInline]


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ('topic_name', 'unit', 'planned_lectures', 'planned_start_date', 'planned_end_date', 'is_completed')
    search_fields = ('topic_name', 'unit__unit_name', 'unit__course__course_name')
    list_filter = ('is_completed', 'unit__course')


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'course')
    search_fields = ('student__username', 'course__course_name')
    list_filter = ('course',)