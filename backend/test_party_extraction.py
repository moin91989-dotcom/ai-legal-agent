from ollama import Client
import time

client = Client(
    host="http://127.0.0.1:11434",
    timeout=60,
)

prompt = """
Extract the parties.

Return ONLY JSON:
{
  "parties": [
    {
      "name": "string",
      "role": "plaintiff or defendant"
    }
  ]
}

Text:
Plaintiff Ali sued Defendant Usman.
""".strip()

start = time.time()

response = client.chat(
    model="qwen3:4b",
    messages=[
        {
            "role": "user",
            "content": prompt,
        }
    ],
    think=False,
    format="json",
    options={
        "temperature": 0,
        "num_ctx": 512,
    },
)

print("RESPONSE:")
print(response.message.content)
print("SECONDS:", round(time.time() - start, 2))