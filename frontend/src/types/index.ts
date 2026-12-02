export type UserRole = "Administrator" | "Investigator" | "Analyst" | "Viewer";

export interface UserProfile {
  id: number;
  username: string;
  email: string;
  full_name: string;
  role: UserRole;
  permissions: Record<string, unknown>;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface CaseItem {
  id: number;
  case_code: string;
  title: string;
  description: string | null;
  incident_type: string;
  status: "Pending" | "Processing" | "Completed" | "Failed" | "Paused" | "Archived";
  priority: string;
  investigator_id: number;
  investigator_name: string;
  quota_mb: number;
  storage_used_bytes: number;
  storage_used_mb: number;
  remaining_mb: number;
  quota_warning: boolean;
  quota_exceeded: boolean;
  quota_warning_mb: number;
  is_archived: boolean;
  archived_at: string | null;
  encryption_enabled: boolean;
  evidence_count: number;
  conclusions: string | null;
  error_message: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  one_time_recovery_key?: string;
}

export interface EvidenceItem {
  id: number;
  evidence_uid: string;
  case_id: number;
  case_code: string;
  original_filename: string;
  category: string;
  mime_type: string;
  detected_signature: string;
  extension: string;
  file_size_bytes: number;
  is_encrypted: boolean;
  integrity_status: string;
  suspicious_flag: boolean;
  suspicious_reason: string | null;
  malware_scan_status: string;
  processing_status: string;
  investigator_name: string;
  sha256: string | null;
  md5: string | null;
  working_sha256: string | null;
  uploaded_at: string;
  processed_at: string | null;
  metadata?: {
    file_created_at: string | null;
    file_modified_at: string | null;
    file_accessed_at: string | null;
    file_birth_at: string | null;
    gps_latitude: number | null;
    gps_longitude: number | null;
    camera_make: string | null;
    camera_model: string | null;
    device_info: string | null;
    author: string | null;
    software: string | null;
    image_width: number | null;
    image_height: number | null;
    duration_seconds: number | null;
    audio_codec: string | null;
    video_codec: string | null;
    exiftool_used: boolean;
    raw_metadata: Record<string, unknown>;
  };
}

export interface SystemTelemetry {
  cpu_percent: number;
  ram_percent: number;
  ram_used_gb: number;
  ram_total_gb: number;
  disk_read_mb_s: number;
  disk_write_mb_s: number;
  storage_used_gb: number;
  storage_total_gb: number;
  storage_percent: number;
  write_blocker: {
    status: "Green" | "Red" | "Unknown";
    label: string;
    details: string;
    checked_at: number;
  };
  platform: string;
}
