variable "endpoint" {
  description = "Empty for real AWS. For LocalStack: http://localhost:4566"
  type        = string
  default     = ""
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "name" {
  type    = string
  default = "terremoto"
}

variable "feed_url" {
  description = "Empty means the live USGS query for Chile (last 24 h). s3://bucket/key or https:// also work."
  type        = string
  default     = ""
}

variable "feed_bucket_arn_pattern" {
  description = "Objects the function may read as a feed (only used when feed_url is an s3:// URL)."
  type        = string
  default     = "arn:aws:s3:::terremoto-feed/*"
}

variable "min_alert_mag" {
  type    = number
  default = 4.5
}

variable "summarizer" {
  description = "template | ollama | bedrock"
  type        = string
  default     = "template"
}

variable "ollama_host" {
  type    = string
  default = ""
}

variable "ollama_model" {
  type    = string
  default = "qwen2.5:3b"
}

variable "schedule" {
  type    = string
  default = "rate(5 minutes)"
}

variable "enable_cloudfront" {
  description = "Real AWS only. LocalStack community does not implement CloudFront."
  type        = bool
  default     = false
}

variable "lambda_timeout" {
  description = "Seconds the function may run. 60 is enough for the template summarizer; a CPU-only local model needs more."
  type        = number
  default     = 60
}
