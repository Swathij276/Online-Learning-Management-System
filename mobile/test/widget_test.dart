import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:syllabus_tracker/app/app.dart';
import 'package:syllabus_tracker/app/theme/app_theme.dart';
import 'package:syllabus_tracker/core/constants/api_config.dart';
import 'package:syllabus_tracker/core/network/providers.dart';
import 'package:syllabus_tracker/core/storage/preferences_service.dart';
import 'package:syllabus_tracker/core/storage/secure_storage_service.dart';
import 'package:syllabus_tracker/features/auth/domain/user_model.dart';
import 'package:syllabus_tracker/features/profile/presentation/profile_screen.dart';
import 'package:syllabus_tracker/features/subjects/domain/course_models.dart';

class _FakeSecureStorage extends SecureStorageService {
  String? _access;
  String? _refresh;
  Map<String, dynamic>? _user;

  @override
  Future<void> saveTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    _access = accessToken;
    _refresh = refreshToken;
  }

  @override
  Future<String?> getAccessToken() async => _access;

  @override
  Future<String?> getRefreshToken() async => _refresh;

  @override
  Future<void> saveUserJson(Map<String, dynamic> user) async {
    _user = user;
  }

  @override
  Future<Map<String, dynamic>?> getUserJson() async => _user;

  @override
  Future<void> clearAll() async {
    _access = null;
    _refresh = null;
    _user = null;
  }
}

void main() {
  test('AppUser parses roles accurately', () {
    final student = AppUser.fromJson({
      'id': 1,
      'username': 'stu1',
      'role': 'Student',
      'user_type': 'student',
    });
    final teacher = AppUser.fromJson({
      'id': 2,
      'username': 'teach1',
      'role': 'Teacher',
      'user_type': 'teacher',
    });
    final principal = AppUser.fromJson({
      'id': 3,
      'username': 'prin1',
      'role': 'Principal',
      'user_type': 'principal',
    });

    expect(student.role, UserRole.student);
    expect(teacher.role, UserRole.teacher);
    expect(principal.role, UserRole.principal);
  });

  test('CourseModel parses syllabus completion metrics', () {
    final course = CourseModel.fromJson({
      'id': 10,
      'course_name': 'Operating Systems',
      'class_name': 'MCA',
      'teacher_id': 2,
      'teacher_username': 'prof',
      'teacher_name': 'Prof. Rao',
      'total_planned_lectures': 30,
      'total_units': 4,
      'total_topics': 10,
      'completed_topics': 4,
      'pending_topics': 6,
      'completion_percentage': 40,
      'is_behind_schedule': true,
    });

    expect(course.courseName, 'Operating Systems');
    expect(course.completionPercentage, 40);
    expect(course.isBehindSchedule, isTrue);
  });

  test('ApiConfig builds clean API v1 URL', () {
    expect(
      ApiConfig.apiBase('http://10.0.2.2:8000/'),
      'http://10.0.2.2:8000/api/v1',
    );
  });

  testWidgets('SyllabusTrackerApp renders welcome screen when logged out', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          preferencesServiceProvider
              .overrideWithValue(PreferencesService(prefs)),
          secureStorageProvider.overrideWithValue(_FakeSecureStorage()),
        ],
        child: const SyllabusTrackerApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Sign In to Continue'), findsOneWidget);
  });

  testWidgets('ProfileScreen renders Sign Out / Logout button without ink key error', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final fakeStorage = _FakeSecureStorage();
    await fakeStorage.saveTokens(accessToken: 'tok', refreshToken: 'ref');
    await fakeStorage.saveUserJson({
      'id': 1,
      'username': 'stu1',
      'email': 'stu1@edu.test',
      'role': 'Student',
      'user_type': 'student',
    });

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          preferencesServiceProvider.overrideWithValue(PreferencesService(prefs)),
          secureStorageProvider.overrideWithValue(fakeStorage),
        ],
        child: MaterialApp(
          theme: AppTheme.light,
          home: const ProfileScreen(),
        ),
      ),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 100));

    await tester.scrollUntilVisible(find.text('Sign Out / Logout'), 200);
    expect(find.text('Sign Out / Logout'), findsOneWidget);
  });
}
