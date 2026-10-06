from ollama import Client
import time

client = Client(
    host="http://127.0.0.1:11434",
    timeout=60,
)

start = time.time()

response = client.chat(
    model="qwen3:4b",
    messages=[
        {
            "role": "user",
            "content": 'Return exactly this JSON: {"summary":"OK","parties":[],"facts":[],"events":[],"claims":[]}',
        }
    ],
    think=False,
    format="json",
    options={
        "temperature": 0,
        "num_ctx": 2048,
    },
)

print("RESPONSE:", response.message.content)
print("SECONDS:", round(time.time() - start, 2))
