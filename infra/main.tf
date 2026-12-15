terraform {
  required_version = ">= 1.5"
  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 5.80" }
    archive = { source = "hashicorp/archive", version = "~> 2.7" }
  }
}

# When `endpoint` is empty this is a normal AWS provider. When it points at LocalStack,
# every service call goes there instead. Nothing else in this file changes.
locals {
  local = var.endpoint != ""
}

provider "aws" {
  region                      = var.region
  access_key                  = local.local ? "test" : null
  secret_key                  = local.local ? "test" : null
  skip_credentials_validation = local.local
  skip_requesting_account_id  = local.local
  skip_metadata_api_check     = local.local
  s3_use_path_style           = local.local

  endpoints {
    s3         = local.local ? var.endpoint : null
    lambda     = local.local ? var.endpoint : null
    iam        = local.local ? var.endpoint : null
    sts        = local.local ? var.endpoint : null
    events     = local.local ? var.endpoint : null
    logs       = local.local ? var.endpoint : null
    cloudfront = local.local ? var.endpoint : null
  }
}

# ---------- storage ----------

resource "aws_s3_bucket" "site" {
  bucket        = "${var.name}-site"
  force_destroy = true
}

resource "aws_s3_bucket_website_configuration" "site" {
  bucket = aws_s3_bucket.site.id
  index_document { suffix = "index.html" }
}

resource "aws_s3_bucket_public_access_block" "site" {
  bucket                  = aws_s3_bucket.site.id
  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}

resource "aws_s3_bucket_policy" "site_read" {
  bucket     = aws_s3_bucket.site.id
  depends_on = [aws_s3_bucket_public_access_block.site]
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "PublicReadForTheMap"
      Effect    = "Allow"
      Principal = "*"
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.site.arn}/*"
    }]
  })
}

resource "aws_s3_bucket" "state" {
  bucket        = "${var.name}-state"
  force_destroy = true
}

resource "aws_s3_object" "site_files" {
  for_each     = { for f in ["index.html", "app.js", "outline.json", "style.css"] : f => f }
  bucket       = aws_s3_bucket.site.id
  key          = each.value
  source       = "${path.module}/../site/${each.value}"
  etag         = filemd5("${path.module}/../site/${each.value}")
  content_type = lookup({ html = "text/html", js = "application/javascript", json = "application/json", css = "text/css" }, element(split(".", each.value), length(split(".", each.value)) - 1), "binary/octet-stream")
}

# ---------- function ----------

data "archive_file" "lambda" {
  type        = "zip"
  source_dir  = "${path.module}/../src"
  output_path = "${path.module}/.build/lambda.zip"
  excludes    = ["**/__pycache__/**"]
}

resource "aws_iam_role" "lambda" {
  name = "${var.name}-lambda"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

# Least privilege: read and write only the two buckets, and write its own logs.
resource "aws_iam_role_policy" "lambda" {
  name = "${var.name}-lambda"
  role = aws_iam_role.lambda.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = ["${aws_s3_bucket.site.arn}/*", "${aws_s3_bucket.state.arn}/*"] },
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = [aws_s3_bucket.state.arn] },
      { Effect = "Allow", Action = ["s3:GetObject"], Resource = [var.feed_bucket_arn_pattern] },
      { Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"], Resource = "*" },
    ]
  })
}

resource "aws_lambda_function" "alerter" {
  function_name    = var.name
  role             = aws_iam_role.lambda.arn
  runtime          = "python3.12"
  handler          = "terremoto.handler.lambda_handler"
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  timeout          = var.lambda_timeout
  memory_size      = 256

  environment {
    variables = {
      SITE_BUCKET   = aws_s3_bucket.site.id
      STATE_BUCKET  = aws_s3_bucket.state.id
      FEED_URL      = var.feed_url
      MIN_ALERT_MAG = tostring(var.min_alert_mag)
      SUMMARIZER    = var.summarizer
      OLLAMA_HOST   = var.ollama_host
      OLLAMA_MODEL  = var.ollama_model
    }
  }
}

# ---------- schedule ----------

resource "aws_cloudwatch_event_rule" "every" {
  name                = "${var.name}-schedule"
  schedule_expression = var.schedule
}

resource "aws_cloudwatch_event_target" "alerter" {
  rule = aws_cloudwatch_event_rule.every.name
  arn  = aws_lambda_function.alerter.arn
}

resource "aws_lambda_permission" "events" {
  statement_id  = "AllowEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.alerter.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.every.arn
}

# ---------- CDN (real AWS only: LocalStack community has no CloudFront) ----------

resource "aws_cloudfront_distribution" "map" {
  count               = var.enable_cloudfront ? 1 : 0
  enabled             = true
  default_root_object = "index.html"

  origin {
    domain_name = aws_s3_bucket_website_configuration.site.website_endpoint
    origin_id   = "site"
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  default_cache_behavior {
    target_origin_id       = "site"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    min_ttl                = 0
    default_ttl            = 60
    max_ttl                = 300
    forwarded_values {
      query_string = false
      cookies { forward = "none" }
    }
  }

  restrictions {
    geo_restriction { restriction_type = "none" }
  }

  viewer_certificate { cloudfront_default_certificate = true }
}
