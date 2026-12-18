-- Demo fixtures for a newly migrated, dedicated development database. Run once.
-- Duplicate keys fail instead of overwriting or silently skipping existing records.
-- Password values are one-way hashes; they are not credentials for the existing mock login API.
START TRANSACTION;
INSERT INTO roles (id, name, description) VALUES
  (1, 'student', 'Enrolled student'), (2, 'mentor', 'Assigned student mentor'),
  (3, 'staff', 'Academic or administrative staff'), (4, 'hod', 'Department head'),
  (5, 'admin', 'System administrator');
INSERT INTO departments (id, code, name) VALUES (1, 'CS', 'Computer Science');
INSERT INTO semesters (id, department_id, academic_year, term, starts_on, ends_on, is_active)
VALUES (1, 1, '2026-2027', 5, '2026-08-01', '2026-12-31', 1);
INSERT INTO subjects (id, department_id, semester_id, code, name, credits) VALUES
  (1, 1, 1, 'CS501', 'Database Systems', 4),
  (2, 1, 1, 'CS502', 'Artificial Intelligence', 4),
  (3, 1, 1, 'CS503', 'Computer Networks', 3);
INSERT INTO users (id, role_id, department_id, email, full_name, password_hash) VALUES
  (1, 1, 1, 'student@college.edu', 'Aarav Deshmukh', 'scrypt:32768:8:1$wNlS3YCHdoUe34RD$c01eb02d1cecfe5645b7e6661bc0fedc3621bf9c841df8614947373ea915018c5e85bba83466c90e016cc974385931eb96fe9bc80dee4c815a282d6e55f59473'),
  (2, 2, 1, 'mentor@college.edu', 'Dr. Meera Kulkarni', 'scrypt:32768:8:1$ZeimBYKP4S3Va0dG$bec332f04bed1c040cf373bc84339454c176f53b8ff03fc22d5274f2f8f864452f5a09428735a5f781a586af17002ca115a09f1bce2c5bd17aec0c06943bf458'),
  (3, 3, 1, 'staff@college.edu', 'Prof. Vikram Shah', 'scrypt:32768:8:1$pxRJGkjfpEIG2YQ7$262b31cb0ba747e76ff24bf5dc90eb7e21997e1987a28ff893112da956acb2c4795c8a8c84b67fa6f75347145968131a9ae80ad4f6a697c02b7a710f6ed134aa'),
  (4, 4, 1, 'hod@college.edu', 'Dr. Ananya Rao', 'scrypt:32768:8:1$3w7VDGE6iTu1pFwp$3c524711527f3b60441727946a1291b0e6af80266096bf5959deac94da89304d67fc4e38d20be50d68b3fb73d41c1c2ffe7721ec99301322597ef2af4313d7e5'),
  (5, 5, NULL, 'admin@college.edu', 'Kunal Shinde', 'scrypt:32768:8:1$Fvq3F2zBvdFVh1co$10a3a9ab739146e7d38f9d228c878fb322b31c285e3449d0df519473605d4e3a82f9956068044f81afa86c4232e4249c203803ad34301ca412af6fa7f34f1cf9'),
  (6, 1, 1, 'sneha.kulkarni@college.edu', 'Sneha Kulkarni', 'scrypt:32768:8:1$4NwhC0GZPlE0gNXZ$30617f86a08f74afb99a51e3656f6f75275e88aba632419342644b46eaa6cad4543b34d841b4a713ae684e369d37e74477196281bc20e8605d576532fe6bf47c');
INSERT INTO students (id, user_id, department_id, semester_id, roll_number, division, enrolled_on, status) VALUES
  (1, 1, 1, 1, 'CS21001', 'A', '2023-08-01', 'active'),
  (2, 6, 1, 1, 'CS21002', 'A', '2023-08-01', 'active');
INSERT INTO mentors (id, user_id, employee_number, max_mentees) VALUES (1, 2, 'EMP-M-001', 30);
INSERT INTO staff (id, user_id, employee_number, job_title) VALUES (1, 3, 'EMP-S-001', 'Subject instructor');
INSERT INTO mentor_assignments (id, mentor_id, student_id, semester_id, starts_on, status)
VALUES (1, 1, 1, 1, '2026-08-01', 'active');
INSERT INTO iot_devices (id, department_id, device_code, name, device_type, hardware_model, location, status)
VALUES (1, 1, 'CS-LAB-01', 'Computer Lab Attendance Device', 'fingerprint_attendance', 'ESP32-WROOM-32 + R307S', 'Computer Lab 1', 'active');
INSERT INTO fingerprint_mappings (id, device_id, student_id, fingerprint_id, is_active)
VALUES (1, 1, 1, 7, 1);
INSERT INTO class_sessions (id, subject_id, semester_id, recorded_by_user_id, session_date, starts_at, ends_at, section, title)
VALUES (1, 1, 1, 3, '2026-12-17', '09:00:00', '10:00:00', 'A', 'Database Systems Lecture');
INSERT INTO attendance_records (id, class_session_id, student_id, device_id, marked_by_user_id, status, source)
VALUES (1, 1, 1, 1, 3, 'present', 'device'), (2, 1, 2, NULL, 3, 'absent', 'manual');
INSERT INTO instructions (id, author_user_id, department_id, audience_role_id, title, body, status, published_at)
VALUES (1, 2, 1, 1, 'Project review guidance', 'Bring a draft abstract for review.', 'published', '2026-12-15 09:00:00');
INSERT INTO tasks (id, created_by_user_id, department_id, semester_id, subject_id, title, description, due_at, status)
VALUES (1, 2, 1, 1, 1, 'Mini project abstract', 'Prepare a short DBMS project abstract.', '2026-12-20 17:00:00', 'published');
INSERT INTO task_submissions (id, task_id, student_id, content, submitted_at, status)
VALUES (1, 1, 1, 'Initial project abstract draft.', '2026-12-17 12:00:00', 'submitted');
INSERT INTO notifications (id, recipient_user_id, sender_user_id, title, message, read_at)
VALUES (1, 1, 2, 'Mentor meeting', 'Please meet this week.', NULL),
  (2, 6, 4, 'Department notice', 'Review the current term instructions.', NULL);
INSERT INTO audit_logs (id, actor_user_id, action, entity_type, entity_id, details)
VALUES (1, 5, 'demo.seeded', 'database', 'mentor_mentee_dev', JSON_OBJECT('source', 'seed.sql'));
COMMIT;
