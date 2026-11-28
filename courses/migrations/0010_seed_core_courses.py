from django.db import migrations


CORE_COURSES = [
    {
        'course_name': 'Gen AI',
        'course_code': 'CS-GAI',
        'class_name': 'MCA / B.Tech AI Track',
        'semester': 'Sem 3',
        'academic_year': '2026-27',
        'description': 'Generative AI, Large Language Models, Prompt Engineering, RAG, and Multimodal Systems.',
        'total_planned_lectures': 36,
        'units': ['Unit 1: Foundations of Generative Models', 'Unit 2: Transformers, LLMs & RAG'],
    },
    {
        'course_name': 'MAD',
        'course_code': 'CS-MAD',
        'class_name': 'MCA / Mobile Track',
        'semester': 'Sem 3',
        'academic_year': '2026-27',
        'description': 'Mobile Application Development using Flutter, Android Architecture, State Management & REST APIs.',
        'total_planned_lectures': 40,
        'units': ['Unit 1: Flutter & Dart Fundamentals', 'Unit 2: State Management, APIs & Deployment'],
    },
    {
        'course_name': 'Data Analytics',
        'course_code': 'CS-DA',
        'class_name': 'MCA / Analytics Track',
        'semester': 'Sem 2',
        'academic_year': '2026-27',
        'description': 'Data Wrangling, Exploratory Data Analysis, Visualization, Statistical Modeling & Dashboards.',
        'total_planned_lectures': 35,
        'units': ['Unit 1: Python, Pandas & Data Cleaning', 'Unit 2: Statistical Analysis & Visualization'],
    },
    {
        'course_name': 'MERN Full Stack',
        'course_code': 'CS-MERN',
        'class_name': 'MCA / Web Track',
        'semester': 'Sem 3',
        'academic_year': '2026-27',
        'description': 'Full-stack web development with MongoDB, Express.js, React, and Node.js.',
        'total_planned_lectures': 42,
        'units': ['Unit 1: MongoDB & Express REST APIs', 'Unit 2: React Frontend & Full-Stack Integration'],
    },
    {
        'course_name': 'Node.js',
        'course_code': 'CS-NODE',
        'class_name': 'MCA / Backend Track',
        'semester': 'Sem 2',
        'academic_year': '2026-27',
        'description': 'Asynchronous JavaScript, Event Loop, Express Architecture, Authentication & Microservices.',
        'total_planned_lectures': 30,
        'units': ['Unit 1: Node.js Core & Asynchronous Patterns', 'Unit 2: Express, JWT Auth & Production APIs'],
    },
]


def seed_core_courses(apps, schema_editor):
    CustomUser = apps.get_model('accounts', 'CustomUser')
    Course = apps.get_model('courses', 'Course')
    Unit = apps.get_model('courses', 'Unit')

    teacher = CustomUser.objects.filter(role='Teacher').first() or CustomUser.objects.first()
    if teacher is None:
        # Empty/fresh test database — skip seeding
        return

    for item in CORE_COURSES:
        course, created = Course.objects.get_or_create(
            course_name=item['course_name'],
            defaults={
                'course_code': item['course_code'],
                'class_name': item['class_name'],
                'semester': item['semester'],
                'academic_year': item['academic_year'],
                'description': item['description'],
                'teacher': teacher,
                'total_planned_lectures': item['total_planned_lectures'],
                'allow_self_enrollment': True,
            },
        )
        if created:
            for unit_name in item['units']:
                Unit.objects.create(course=course, unit_name=unit_name, planned_lectures=10)


class Migration(migrations.Migration):

    dependencies = [
        ('courses', '0009_coursequiz_coursevideo_quizresult'),
    ]

    operations = [
        migrations.RunPython(seed_core_courses, migrations.RunPython.noop),
    ]

