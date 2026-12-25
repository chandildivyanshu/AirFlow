"""Test-only worker entry point. No provider requests are made."""

import app.runtime as runtime


def mock_completion(provider: str, model: str, key: str, instructions: str, prompt: str):
    if (provider, model, key) != ("deepseek", "deepseek-flash", "smoke-test-only"):
        raise AssertionError("Unexpected smoke-test provider configuration")
    return f"Mock result: {prompt}", {"input_tokens": 4, "output_tokens": 3, "total_tokens": 7}


runtime.complete = mock_completion

if __name__ == "__main__":
    from app.jobs import main

    main()
