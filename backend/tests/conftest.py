import os

# Tests and their subprocesses must never load a developer's local .env.
os.environ["PLATFORM_DISABLE_DOTENV"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["PLATFORM_TEST_DATABASE_URL"] = "sqlite://"
for name in (
    "DEEPSEEK_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "MISTRAL_API_KEY",
    "OPENROUTER_API_KEY",
    "XAI_API_KEY",
    "COMPOSIO_API_KEY",
):
    os.environ.pop(name, None)
