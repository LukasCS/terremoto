output "function_name" {
  value = aws_lambda_function.alerter.function_name
}

output "site_bucket" {
  value = aws_s3_bucket.site.id
}

output "state_bucket" {
  value = aws_s3_bucket.state.id
}

output "schedule_rule" {
  value = aws_cloudwatch_event_rule.every.name
}

output "website_endpoint" {
  value = aws_s3_bucket_website_configuration.site.website_endpoint
}

output "cloudfront_domain" {
  value = var.enable_cloudfront ? aws_cloudfront_distribution.map[0].domain_name : ""
}
