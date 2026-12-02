CREATE DATABASE IF NOT EXISTS voice_fraud
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE voice_fraud;

CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(255) NOT NULL,
  phone VARCHAR(255) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(20) NOT NULL DEFAULT 'user',
  preferred_language VARCHAR(8) NOT NULL DEFAULT 'en',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_users_email (email),
  UNIQUE KEY uq_users_phone (phone)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS admin_users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_admin_user (user_id),
  CONSTRAINT fk_admin_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS language_preferences (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  language_code VARCHAR(8) NOT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_language_user (user_id),
  CONSTRAINT fk_language_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS call_records (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  caller_number VARCHAR(32) NULL,
  contact_saved TINYINT(1) NOT NULL DEFAULT 0,
  source VARCHAR(32) NOT NULL,
  audio_relpath VARCHAR(255) NULL,
  audio_sha256 CHAR(64) NULL,
  audio_mime VARCHAR(64) NULL,
  duration_seconds DOUBLE NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_calls_user (user_id),
  KEY ix_calls_caller (caller_number),
  KEY ix_calls_created (created_at),
  CONSTRAINT fk_calls_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS voice_analysis (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  call_record_id INT NULL,
  label VARCHAR(20) NULL,
  confidence DOUBLE NULL,
  probabilities TEXT NULL,
  features TEXT NULL,
  model_version VARCHAR(80) NULL,
  dataset_name VARCHAR(160) NULL,
  error_code VARCHAR(64) NULL,
  error_message TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_voice_user (user_id),
  KEY ix_voice_created (created_at),
  CONSTRAINT fk_voice_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_voice_call FOREIGN KEY (call_record_id) REFERENCES call_records(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS speech_transcripts (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  call_record_id INT NULL,
  language VARCHAR(16) NULL,
  transcript TEXT NULL,
  model_name VARCHAR(80) NULL,
  error_code VARCHAR(64) NULL,
  error_message TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_transcript_user (user_id),
  CONSTRAINT fk_transcript_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_transcript_call FOREIGN KEY (call_record_id) REFERENCES call_records(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS nlp_analysis (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  transcript_id INT NULL,
  call_record_id INT NULL,
  source_text TEXT NOT NULL,
  language VARCHAR(16) NULL,
  suspicious_intent TINYINT(1) NOT NULL,
  detected_requests TEXT NOT NULL,
  explanation TEXT NOT NULL,
  risk_score DOUBLE NOT NULL,
  confidence DOUBLE NOT NULL,
  model_name VARCHAR(80) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_nlp_user (user_id),
  CONSTRAINT fk_nlp_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_nlp_transcript FOREIGN KEY (transcript_id) REFERENCES speech_transcripts(id) ON DELETE SET NULL,
  CONSTRAINT fk_nlp_call FOREIGN KEY (call_record_id) REFERENCES call_records(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS risk_assessments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  call_record_id INT NULL,
  voice_analysis_id INT NULL,
  nlp_analysis_id INT NULL,
  score DOUBLE NOT NULL,
  category VARCHAR(16) NOT NULL,
  explanation TEXT NOT NULL,
  signals TEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_risk_user (user_id),
  KEY ix_risk_category (category),
  KEY ix_risk_created (created_at),
  CONSTRAINT fk_risk_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_risk_call FOREIGN KEY (call_record_id) REFERENCES call_records(id) ON DELETE SET NULL,
  CONSTRAINT fk_risk_voice FOREIGN KEY (voice_analysis_id) REFERENCES voice_analysis(id) ON DELETE SET NULL,
  CONSTRAINT fk_risk_nlp FOREIGN KEY (nlp_analysis_id) REFERENCES nlp_analysis(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS otp_verifications (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  phone VARCHAR(255) NOT NULL,
  purpose VARCHAR(64) NOT NULL,
  code_hash CHAR(64) NOT NULL,
  expires_at DATETIME NOT NULL,
  attempts INT NOT NULL DEFAULT 0,
  max_attempts INT NOT NULL,
  consumed TINYINT(1) NOT NULL DEFAULT 0,
  delivery_status VARCHAR(32) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_otp_user (user_id),
  KEY ix_otp_phone (phone),
  KEY ix_otp_created (created_at),
  CONSTRAINT fk_otp_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notifications (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  language VARCHAR(8) NOT NULL,
  event_key VARCHAR(64) NOT NULL,
  title VARCHAR(200) NOT NULL,
  body TEXT NOT NULL,
  channel VARCHAR(32) NOT NULL,
  severity VARCHAR(16) NOT NULL,
  delivery_status VARCHAR(64) NOT NULL,
  delivery_detail TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_notifications_user (user_id),
  KEY ix_notifications_created (created_at),
  CONSTRAINT fk_notifications_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;
