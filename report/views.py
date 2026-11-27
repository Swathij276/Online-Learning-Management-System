import csv
from datetime import datetime
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors

from courses.models import Course, Enrollment
from accounts.decorators import teacher_required, student_required


# ==============================
# TEACHER REPORT
# ==============================
@teacher_required
def teacher_report(request):
    if request.user.is_superuser or request.user.is_principal_role:
        courses = Course.objects.all().prefetch_related('units__topics')
    else:
        courses = Course.objects.filter(teacher=request.user).prefetch_related('units__topics')

    course_data = []
    total_completed = 0
    total_pending = 0

    for c in courses:
        comp = c.get_completion_percentage()
        completed = c.get_completed_topics_count()
        pending = c.get_pending_topics_count()
        total_completed += completed
        total_pending += pending

        course_data.append({
            'course': c,
            'course_name': c.course_name,
            'class_name': c.class_name,
            'completion': comp,
            'completed_topics': completed,
            'pending_topics': pending,
            'total_topics': c.get_total_topics(),
            'behind': c.is_behind_schedule()
        })

    return render(request, 'report/teacher_report.html', {
        'courses': course_data,
        'completed_topics': total_completed,
        'pending_topics': total_pending,
    })


# ==============================
# STUDENT REPORT
# ==============================
@student_required
def student_report(request):
    enrollments = Enrollment.objects.filter(student=request.user).select_related('course')
    course_data = []
    total_completed = 0
    total_pending = 0

    for enroll in enrollments:
        c = enroll.course
        comp = c.get_completion_percentage()
        completed = c.get_completed_topics_count()
        pending = c.get_pending_topics_count()
        total_completed += completed
        total_pending += pending

        course_data.append({
            'course': c,
            'course_name': c.course_name,
            'class_name': c.class_name,
            'teacher': c.teacher.username,
            'completion': comp,
            'completed_topics': completed,
            'pending_topics': pending,
            'total_topics': c.get_total_topics(),
            'behind': c.is_behind_schedule()
        })

    return render(request, 'report/student_report.html', {
        'courses': course_data,
        'completed_topics': total_completed,
        'pending_topics': total_pending,
    })


# ==============================
# DOWNLOAD CSV REPORT
# ==============================
@login_required
def download_csv_report(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="syllabus_report.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Course Name', 'Class Name', 'Teacher', 'Total Topics',
        'Completed Topics', 'Pending Topics', 'Completion %', 'Status'
    ])

    if request.user.is_teacher_role and not request.user.is_superuser:
        courses = Course.objects.filter(teacher=request.user)
    elif request.user.is_student_role and not request.user.is_superuser:
        courses = [e.course for e in Enrollment.objects.filter(student=request.user).select_related('course')]
    else:
        courses = Course.objects.all()

    for c in courses:
        comp = c.get_completion_percentage()
        status = "Behind Schedule" if comp < 50 else "On Track"
        writer.writerow([
            c.course_name,
            c.class_name,
            c.teacher.username,
            c.get_total_topics(),
            c.get_completed_topics_count(),
            c.get_pending_topics_count(),
            f"{comp}%",
            status
        ])

    return response


# ==============================
# DOWNLOAD PDF REPORT
# ==============================
@login_required
def download_pdf_report(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="syllabus_report.pdf"'

    p = canvas.Canvas(response, pagesize=letter)
    width, height = letter

    # Header Background Banner
    p.setFillColorRGB(0.42, 0.39, 1.0)  # Primary Purple #6c63ff
    p.rect(0, height - 90, width, 90, fill=1, stroke=0)

    # Title
    p.setFillColor(colors.white)
    p.setFont("Helvetica-Bold", 22)
    p.drawString(45, height - 45, "📚 Syllabus Tracker — Academic Progress Report")

    p.setFont("Helvetica", 11)
    p.drawString(45, height - 68, f"Generated: {datetime.now().strftime('%d %b %Y, %I:%M %p')}  |  Account: {request.user.username} ({request.user.role})")

    # Table Setup
    y = height - 130
    p.setFillColor(colors.black)

    # Column Headers
    p.setFont("Helvetica-Bold", 11)
    p.drawString(45, y, "Course Name")
    p.drawString(200, y, "Class")
    p.drawString(290, y, "Completed / Total")
    p.drawString(420, y, "Progress")
    p.drawString(500, y, "Status")

    y -= 10
    p.setStrokeColorRGB(0.8, 0.8, 0.8)
    p.setLineWidth(1)
    p.line(45, y, width - 45, y)
    y -= 25

    if request.user.is_teacher_role and not request.user.is_superuser:
        courses = Course.objects.filter(teacher=request.user)
    elif request.user.is_student_role and not request.user.is_superuser:
        courses = [e.course for e in Enrollment.objects.filter(student=request.user).select_related('course')]
    else:
        courses = Course.objects.all()

    p.setFont("Helvetica", 10)

    if not courses:
        p.drawString(45, y, "No course data available.")
        y -= 20
    else:
        for course in courses:
            comp = course.get_completion_percentage()
            completed = course.get_completed_topics_count()
            total = course.get_total_topics()
            status = "Behind" if comp < 50 else "On Track"

            p.drawString(45, y, str(course.course_name)[:25])
            p.drawString(200, y, str(course.class_name)[:15])
            p.drawString(290, y, f"{completed} of {total} topics")
            p.drawString(420, y, f"{comp}%")

            if status == "Behind":
                p.setFillColorRGB(0.85, 0.2, 0.2)
            else:
                p.setFillColorRGB(0.1, 0.65, 0.3)
            p.drawString(500, y, status)
            p.setFillColor(colors.black)

            y -= 25

            if y < 80:
                p.showPage()
                y = height - 60

    # Footer
    p.setStrokeColorRGB(0.85, 0.85, 0.85)
    p.line(45, 50, width - 45, 50)
    p.setFont("Helvetica-Oblique", 9)
    p.setFillColor(colors.dimgray)
    p.drawString(45, 35, "Official Syllabus Progress Report — Generated via Syllabus Tracker System")
    p.drawRightString(width - 45, 35, "Confidential Academic Document")

    p.save()
    return response