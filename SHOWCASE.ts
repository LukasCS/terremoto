  {
    slug: 'terremoto',
    row: 1,
    skill: 'AWS serverless',
    name: 'Terremoto',
    tagline: 'A serverless alerter for earthquakes in Chile, with a map page.',
    summary: [
      'Every few minutes an EventBridge schedule runs a Lambda function that reads the USGS feed, writes an alert with a short Spanish summary for each new quake in Chile and remembers what it already sent. The map page is served from S3 and draws the quakes on a plain SVG outline of Chile, coloured by depth.',
      'All of it is Terraform and ran on LocalStack in Docker, not on real AWS, with a recorded month of the public USGS feed. The summary step can use a template or a free local model; a 3B model added claims the data does not support to every summary, so the template stays the default.',
    ],
    kinds: ['backend', 'tool'],
    stack: ['AWS Lambda', 'S3', 'EventBridge', 'Terraform', 'Python', 'LocalStack', 'Ollama'],
    live: { url: 'https://lukascs.github.io/terremoto/', label: 'Open the recorded map', embed: true },
    checks: ['11 of 11 checks on LocalStack from a clean start: apply 14.0 s, 12 alerts for the 12 quakes in Chile, none repeated, the schedule fired the function by itself.', '14 offline tests. The deployed function also ran with Qwen2.5 3B on Ollama: 12 summaries, 44.1 s each on CPU. Not run against real AWS or the live feed.'],
    shots: [
      { file: 'terremoto-1', alt: 'The map page served by the LocalStack S3 website: quakes in northern and central Chile with their Spanish summaries.' },
      { file: 'terremoto-2', alt: 'All quakes of the month in the region, including those in Argentina and Bolivia.' },
    ],
  },
