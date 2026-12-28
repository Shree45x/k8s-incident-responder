"""The AI model that every agent uses.

Try it by hand: python -m responder.agents.model
"""

from dotenv import load_dotenv
from langchain_groq import ChatGroq

MODEL_NAME = "openai/gpt-oss-120b"


def get_model() -> ChatGroq:
    load_dotenv()  # reads GROQ_API_KEY from the .env file
    return ChatGroq(model=MODEL_NAME, temperature=0, max_retries=5)


if __name__ == "__main__":
    reply = get_model().invoke("In one sentence, what does OOMKilled mean in Kubernetes?")
    print(reply.content)
    print(reply.usage_metadata)