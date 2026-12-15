Terremoto - serverless earthquake alerter for Chile with a map page | AWS Lambda, S3, EventBridge, Terraform, Python, LocalStack

- Built a scheduled Lambda that reads the USGS feed, writes Spanish alerts for new quakes in Chile and never repeats one; on a 22-quake recorded sample it wrote 12 alerts in 732 ms and 0 on the second run.
- Wrote the whole stack in Terraform (15 resources: least-privilege role, S3 website, EventBridge schedule) and a one-command check that deploys to LocalStack in 14.0 s and passes 11 of 11 checks.
- Put the summary step behind one interface with a template, a free local model (Qwen2.5 3B on Ollama, 44.1 s per summary on CPU) and an unwired Bedrock version, and measured that the model added unsupported claims to 12 of 12 summaries.

Skills: AWS Lambda, Amazon S3, Amazon EventBridge, IAM, Terraform, Python, boto3, LocalStack, Ollama, SVG
