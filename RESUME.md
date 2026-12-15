Terremoto - serverless earthquake alerter for Chile with a map page | AWS Lambda, S3, EventBridge, Terraform, Python, LocalStack, Ollama

- Built a scheduled AWS Lambda that reads the live USGS earthquake feed, writes Spanish alerts for new quakes in Chile and never repeats one; on a 22-quake recorded sample it wrote 12 alerts in 732 ms and 0 on the second run, and against the live feed it matched a direct USGS query.
- Wrote the whole stack in Terraform (15 resources: least-privilege IAM role, S3 website, EventBridge schedule) and a one-command check that deploys to LocalStack and passes 11 of 11 checks on Linux and Windows, run in GitHub Actions on every push.
- Put the summary step behind one interface (template, local LLM on Ollama, Amazon Bedrock); moving Qwen2.5 3B from CPU to an RTX 5090 cut it from 44.1 s to 1.3 s per summary (34x), and an audit showed the model still added unsupported claims to 12 of 12 summaries, so the template stays the default.

Skills: AWS Lambda, Amazon S3, Amazon EventBridge, IAM, Terraform, Python, boto3, LocalStack, Ollama, GPU inference, LLM output evaluation, SVG
