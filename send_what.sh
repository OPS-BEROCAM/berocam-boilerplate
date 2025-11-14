curl -i -X POST `
  https://graph.facebook.com/v22.0/768219496384865/messages `
  -H 'Authorization: Bearer EAAVEGRMjmOEBP6CUuABSrWkr23oYGniU0gbQEWFbcWgWxdY79VomkY6eZAWf6tsjJc1tmdnZC7lqgN0GrmK1EaJiZCrxrMOTahaiC8stnVwRJ1vp1ANz6qnaMFyYgUiWE3b2jWOTa5aZCUvZBpWR2rdbmxQWn5v3zYsSl0XRVeoioMr0GFMGSUcxws6YvIAkWzyGFxzQYiryuTtZAd8CVK0xZAwzqJI8cSVuVLW6KkjWaG6gJm4o8rDeivAZBwZDZD' `
  -H 'Content-Type: application/json' `
  -d '{ \"messaging_product\": \"whatsapp\", \"to\": \"34685477330\", \"type\": \"template\", \"template\": { \"name\": \"hello_world\", \"language\": { \"code\": \"en_US\" } } }'
