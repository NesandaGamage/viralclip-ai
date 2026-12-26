export type NavPage =
  | "dashboard"
  | "discover"
  | "library"
  | "generator"
  | "captions"
  | "uploads"
  | "scheduled"
  | "analytics"
  | "settings";

export type CaptionPresetId = "modern" | "minimal" | "bold_viral" | "podcast" | "documentary";
export type PrivacyStatus = "private" | "unlisted" | "public";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  auto_publish_enabled: boolean;
  default_caption_preset: CaptionPresetId;
  default_privacy_status: PrivacyStatus;
  preferred_niche: string;
  scoring_weights: Record<string, number>;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token?: string;
  expires_in?: number;
  token_type: string;
  user: UserProfile;
}

export interface CaptionStyle {
  font_family: string;
  font_size: number;
  primary_color: string;
  highlight_color: string;
  outline_color: string;
  outline_width: number;
  background_opacity: number;
  position: "top_safe" | "center" | "bottom_safe";
  margin_v: number;
  uppercase: boolean;
  bold: boolean;
  animation: "pop" | "highlight" | "fade" | "none";
  max_words_per_line: number;
}

export interface CaptionPresetInfo {
  id: CaptionPresetId;
  label: string;
  description: string;
  style: CaptionStyle;
}

export interface SystemConfigStatus {
  app_name: string;
  environment: string;
  database_driver: string;
  media: {
    ffmpeg_available: boolean;
    ffprobe_available: boolean;
    opencv_available: boolean;
    opencv_version: string;
  };
  ai: {
    whisper: {
      configured_provider: string;
      faster_whisper_installed: boolean;
      openai_api_configured: boolean;
      active_engine: string;
    };
    analysis_engine: string;
    gemini_configured: boolean;
    openai_configured: boolean;
  };
  youtube: {
    discovery_api_configured: boolean;
    oauth_configured: boolean;
    daily_quota_limit: number;
    oauth_redirect_uri: string;
    setup_instructions: string;
  };
  caption_presets: CaptionPresetInfo[];
}

export interface ActivityLog {
  id: string;
  level: "info" | "success" | "warning" | "error";
  action: string;
  message: string;
  entity_type: string;
  entity_id: string;
  created_at: string;
}

export interface DashboardSummary {
  videos_discovered_this_week: number;
  viral_opportunities: number;
  videos_analyzed: number;
  clips_generated: number;
  clips_awaiting_approval: number;
  shorts_uploaded: number;
  scheduled_uploads: number;
  total_views_on_shorts: number;
  upload_success_rate: number;
  active_jobs_count: number;
  recent_activity: ActivityLog[];
  workflow_counts: Record<string, number>;
}

export interface QuotaStatus {
  day_key: string;
  used_units: number;
  daily_limit: number;
  remaining_units: number;
  percent_used: number;
}

export interface DiscoveredVideo {
  id: string;
  youtube_video_id: string;
  niche: string;
  discovery_mode: string;
  title: string;
  channel_id: string;
  channel_title: string;
  thumbnail_url: string;
  duration_seconds: number;
  published_at: string;
  views: number;
  likes: number;
  comments: number;
  channel_subscriber_count: number;
  channel_avg_views: number;
  view_velocity_per_hour: number;
  engagement_rate: number;
  relative_performance_ratio: number;
  viral_score: number;
  measured_score_component: number;
  ai_prediction_component: number;
  score_breakdown: {
    measured?: Record<string, number>;
    ai_prediction?: Record<string, number>;
  };
  score_explanation: string;
  source_url: string;
  is_bookmarked: boolean;
  discovered_at: string;
}

export interface SourceVideo {
  id: string;
  discovered_video_id: string | null;
  title: string;
  source_type: string;
  original_filename: string;
  duration_seconds: number;
  width: number;
  height: number;
  fps: number;
  file_size_bytes: number;
  codec: string;
  has_audio: boolean;
  has_thumbnail: boolean;
  rights_confirmed: boolean;
  rights_basis: string;
  rights_notes: string;
  rights_confirmed_at: string | null;
  status: string;
  error_message: string;
  transcript_segment_count: number;
  transcript_preview: string;
  whisper_engine: string;
  analysis_engine: string;
  analysis_summary: {
    summary?: string;
    topics?: string[];
    engine_note?: string;
  };
  scene_cut_count: number;
  clip_count: number;
  created_at: string;
  updated_at: string;
}

export interface BackgroundJob {
  id: string;
  job_type: string;
  entity_type: string;
  entity_id: string;
  status: "queued" | "running" | "completed" | "failed" | "canceled";
  progress_percent: number;
  step_message: string;
  attempt_count: number;
  max_attempts: number;
  error_message: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface CaptionWord {
  word: string;
  start: number;
  end: number;
  highlight: boolean;
}

export interface CaptionSegment {
  id: string;
  start: number;
  end: number;
  text: string;
  words: CaptionWord[];
}

export interface GeneratedClip {
  id: string;
  source_video_id: string;
  source_video_title: string;
  title: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number;
  hook_text: string;
  hook_score: number;
  retention_score: number;
  viral_score: number;
  score_engine: string;
  rationale: string;
  story_complete: boolean;
  has_thumbnail: boolean;
  is_rendered: boolean;
  render_status: "candidate" | "queued" | "rendering" | "rendered" | "failed";
  render_error: string;
  width: number;
  height: number;
  crop_mode: "auto_track" | "center" | "face_focus";
  caption_preset: CaptionPresetId;
  caption_style: CaptionStyle;
  captions: CaptionSegment[];
  youtube_title: string;
  youtube_description: string;
  hashtags: string[];
  tags: string[];
  pinned_comment: string;
  metadata_engine: string;
  is_approved: boolean;
  created_at: string;
  updated_at: string;
}

export interface YouTubeConnection {
  connected: boolean;
  oauth_configured: boolean;
  channel_id: string;
  channel_title: string;
  channel_handle: string;
  channel_thumbnail_url: string;
  subscriber_count: number;
  video_count: number;
  scopes: string[];
  connected_at: string | null;
  setup_instructions: string;
}

export interface UploadJob {
  id: string;
  clip_id: string;
  clip_title: string;
  youtube_video_id: string;
  youtube_url: string;
  title: string;
  description: string;
  tags: string[];
  hashtags: string[];
  privacy_status: PrivacyStatus;
  publish_at: string | null;
  status: "pending" | "scheduled" | "uploading" | "uploaded" | "failed" | "canceled";
  progress_percent: number;
  retry_count: number;
  error_message: string;
  uploaded_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ShortPerformanceItem {
  upload_job_id: string;
  clip_id: string;
  youtube_video_id: string;
  youtube_url: string;
  title: string;
  privacy_status: string;
  caption_preset: string;
  duration_seconds: number;
  viral_score_predicted: number;
  views: number;
  likes: number;
  comments: number;
  engagement_rate: number;
  uploaded_at: string | null;
  last_captured_at: string | null;
}

export interface AnalyticsOverview {
  total_uploaded: number;
  total_failed: number;
  upload_success_rate: number;
  total_views: number;
  total_likes: number;
  total_comments: number;
  avg_engagement_rate: number;
  shorts: ShortPerformanceItem[];
  views_by_preset: { preset: string; views: number; shorts_count: number }[];
  score_weights: Record<string, number>;
  feedback_note: string;
}
