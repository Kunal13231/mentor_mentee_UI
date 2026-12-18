-- MySQL schema generated from models.py and the initial Flask-Migrate revision.
-- Select the pre-created development database before executing this file.
-- This file does not create, drop, or replace a database.
SET NAMES utf8mb4;

CREATE TABLE departments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(20) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	is_active BOOL NOT NULL DEFAULT '1', 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	UNIQUE (code), 
	UNIQUE (name)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE roles (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(32) NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_roles_supported_name CHECK (name IN ('student', 'mentor', 'staff', 'hod', 'admin')), 
	UNIQUE (name)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE iot_devices (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	department_id INTEGER, 
	device_code VARCHAR(64) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	device_type VARCHAR(32) NOT NULL DEFAULT 'fingerprint_attendance', 
	hardware_model VARCHAR(120), 
	location VARCHAR(160), 
	status VARCHAR(20) NOT NULL DEFAULT 'active', 
	last_seen_at DATETIME, 
	metadata JSON, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_iot_device_type CHECK (device_type IN ('fingerprint_attendance', 'other')), 
	CONSTRAINT ck_iot_device_status CHECK (status IN ('active', 'inactive', 'maintenance')), 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE RESTRICT, 
	UNIQUE (device_code)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE semesters (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	department_id INTEGER NOT NULL, 
	academic_year VARCHAR(9) NOT NULL, 
	term INTEGER NOT NULL, 
	starts_on DATE NOT NULL, 
	ends_on DATE NOT NULL, 
	is_active BOOL NOT NULL DEFAULT '0', 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_semester_period UNIQUE (department_id, academic_year, term), 
	CONSTRAINT ck_semester_term CHECK (term BETWEEN 1 AND 12), 
	CONSTRAINT ck_semester_date_range CHECK (ends_on >= starts_on), 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	role_id INTEGER NOT NULL, 
	department_id INTEGER, 
	email VARCHAR(254) NOT NULL, 
	full_name VARCHAR(160) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	phone VARCHAR(32), 
	is_active BOOL NOT NULL DEFAULT '1', 
	last_login_at DATETIME, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_user_email_length CHECK (length(email) > 3), 
	FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE RESTRICT, 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE RESTRICT, 
	UNIQUE (email)
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_users_role_department ON users (role_id, department_id);

CREATE TABLE audit_logs (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	actor_user_id INTEGER, 
	action VARCHAR(120) NOT NULL, 
	entity_type VARCHAR(80), 
	entity_id VARCHAR(80), 
	ip_address VARCHAR(45), 
	details JSON, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_user_id) REFERENCES users (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_audit_entity ON audit_logs (entity_type, entity_id);
CREATE INDEX ix_audit_actor_created ON audit_logs (actor_user_id, created_at);

CREATE TABLE instructions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	author_user_id INTEGER NOT NULL, 
	department_id INTEGER, 
	audience_role_id INTEGER, 
	title VARCHAR(180) NOT NULL, 
	body TEXT NOT NULL, 
	status VARCHAR(20) NOT NULL DEFAULT 'draft', 
	published_at DATETIME, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_instruction_status CHECK (status IN ('draft', 'published', 'archived')), 
	FOREIGN KEY(author_user_id) REFERENCES users (id) ON DELETE RESTRICT, 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE RESTRICT, 
	FOREIGN KEY(audience_role_id) REFERENCES roles (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_instructions_department_published ON instructions (department_id, published_at);

CREATE TABLE mentors (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	employee_number VARCHAR(32) NOT NULL, 
	max_mentees INTEGER NOT NULL DEFAULT '30', 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_mentor_user UNIQUE (user_id), 
	CONSTRAINT ck_mentor_max_mentees CHECK (max_mentees > 0), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT, 
	UNIQUE (employee_number)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE notifications (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	recipient_user_id INTEGER NOT NULL, 
	sender_user_id INTEGER, 
	title VARCHAR(180) NOT NULL, 
	message TEXT NOT NULL, 
	read_at DATETIME, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	FOREIGN KEY(recipient_user_id) REFERENCES users (id) ON DELETE RESTRICT, 
	FOREIGN KEY(sender_user_id) REFERENCES users (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_notifications_recipient_created ON notifications (recipient_user_id, created_at);

CREATE TABLE staff (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	employee_number VARCHAR(32) NOT NULL, 
	job_title VARCHAR(120) NOT NULL, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_staff_user UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT, 
	UNIQUE (employee_number)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE students (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	department_id INTEGER NOT NULL, 
	semester_id INTEGER NOT NULL, 
	roll_number VARCHAR(32) NOT NULL, 
	division VARCHAR(16) NOT NULL, 
	enrolled_on DATE, 
	status VARCHAR(20) NOT NULL DEFAULT 'active', 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_student_user UNIQUE (user_id), 
	CONSTRAINT uq_student_roll_number UNIQUE (roll_number), 
	CONSTRAINT ck_student_status CHECK (status IN ('active', 'inactive', 'graduated', 'withdrawn')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT, 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE RESTRICT, 
	FOREIGN KEY(semester_id) REFERENCES semesters (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_students_department_semester ON students (department_id, semester_id);

CREATE TABLE subjects (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	department_id INTEGER NOT NULL, 
	semester_id INTEGER NOT NULL, 
	code VARCHAR(20) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	credits INTEGER NOT NULL DEFAULT '3', 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_subject_semester_code UNIQUE (department_id, semester_id, code), 
	CONSTRAINT ck_subject_credits CHECK (credits BETWEEN 1 AND 30), 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE RESTRICT, 
	FOREIGN KEY(semester_id) REFERENCES semesters (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE class_sessions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	subject_id INTEGER NOT NULL, 
	semester_id INTEGER NOT NULL, 
	recorded_by_user_id INTEGER, 
	session_date DATE NOT NULL, 
	starts_at TIME NOT NULL, 
	ends_at TIME NOT NULL, 
	section VARCHAR(16) NOT NULL, 
	title VARCHAR(120), 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_class_session_occurrence UNIQUE (subject_id, semester_id, session_date, starts_at, section), 
	CONSTRAINT ck_class_session_time_range CHECK (ends_at > starts_at), 
	FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE RESTRICT, 
	FOREIGN KEY(semester_id) REFERENCES semesters (id) ON DELETE RESTRICT, 
	FOREIGN KEY(recorded_by_user_id) REFERENCES users (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_class_sessions_date_subject ON class_sessions (session_date, subject_id);

CREATE TABLE fingerprint_mappings (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	device_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	fingerprint_id INTEGER NOT NULL, 
	is_active BOOL NOT NULL DEFAULT '1', 
	enrolled_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_fingerprint_device_id UNIQUE (device_id, fingerprint_id), 
	CONSTRAINT uq_fingerprint_device_student UNIQUE (device_id, student_id), 
	CONSTRAINT ck_fingerprint_id_positive CHECK (fingerprint_id > 0), 
	FOREIGN KEY(device_id) REFERENCES iot_devices (id) ON DELETE RESTRICT, 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_fingerprint_student_active ON fingerprint_mappings (student_id, is_active);

CREATE TABLE mentor_assignments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	mentor_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	semester_id INTEGER NOT NULL, 
	starts_on DATE NOT NULL, 
	ends_on DATE, 
	status VARCHAR(20) NOT NULL DEFAULT 'active', 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_student_semester_mentor UNIQUE (student_id, semester_id), 
	CONSTRAINT ck_assignment_dates CHECK (ends_on IS NULL OR ends_on >= starts_on), 
	CONSTRAINT ck_mentor_assignment_status CHECK (status IN ('active', 'completed', 'cancelled')), 
	FOREIGN KEY(mentor_id) REFERENCES mentors (id) ON DELETE RESTRICT, 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE RESTRICT, 
	FOREIGN KEY(semester_id) REFERENCES semesters (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_mentor_assignments_mentor_semester ON mentor_assignments (mentor_id, semester_id);

CREATE TABLE tasks (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	created_by_user_id INTEGER NOT NULL, 
	department_id INTEGER, 
	semester_id INTEGER, 
	subject_id INTEGER, 
	title VARCHAR(180) NOT NULL, 
	description TEXT, 
	due_at DATETIME, 
	status VARCHAR(20) NOT NULL DEFAULT 'draft', 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_task_status CHECK (status IN ('draft', 'published', 'closed')), 
	FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE RESTRICT, 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE RESTRICT, 
	FOREIGN KEY(semester_id) REFERENCES semesters (id) ON DELETE RESTRICT, 
	FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_tasks_department_due ON tasks (department_id, due_at);

CREATE TABLE attendance_records (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	class_session_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	device_id INTEGER, 
	marked_by_user_id INTEGER, 
	status VARCHAR(16) NOT NULL, 
	marked_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	source VARCHAR(20) NOT NULL DEFAULT 'manual', 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_attendance_session_student UNIQUE (class_session_id, student_id), 
	CONSTRAINT ck_attendance_status CHECK (status IN ('present', 'absent', 'excused')), 
	CONSTRAINT ck_attendance_source CHECK (source IN ('manual', 'device', 'import')), 
	FOREIGN KEY(class_session_id) REFERENCES class_sessions (id) ON DELETE RESTRICT, 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE RESTRICT, 
	FOREIGN KEY(device_id) REFERENCES iot_devices (id) ON DELETE RESTRICT, 
	FOREIGN KEY(marked_by_user_id) REFERENCES users (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
CREATE INDEX ix_attendance_student_created ON attendance_records (student_id, created_at);

CREATE TABLE task_submissions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	task_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	content TEXT, 
	attachment_url VARCHAR(500), 
	submitted_at DATETIME, 
	status VARCHAR(20) NOT NULL DEFAULT 'draft', 
	grade NUMERIC(5, 2), 
	feedback TEXT, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_task_submission_student UNIQUE (task_id, student_id), 
	CONSTRAINT ck_task_submission_status CHECK (status IN ('draft', 'submitted', 'late', 'graded')), 
	CONSTRAINT ck_task_submission_grade CHECK (grade IS NULL OR grade BETWEEN 0 AND 100), 
	FOREIGN KEY(task_id) REFERENCES tasks (id) ON DELETE RESTRICT, 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4;
