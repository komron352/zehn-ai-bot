import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.ai_service import generate_reply


def provider(name):
    return {
        "name": name,
        "api_key": "test-only-key",
        "base_url": "https://example.invalid/v1",
        "model": "test-model",
    }


def successful_response(content="Test response"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class GenerateReplyTests(unittest.IsolatedAsyncioTestCase):
    async def test_uses_next_provider_after_primary_fails(self):
        primary_create = AsyncMock(side_effect=RuntimeError("provider unavailable"))
        backup_create = AsyncMock(return_value=successful_response("Backup response"))

        primary_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=primary_create))
        )
        backup_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=backup_create))
        )

        with (
            patch("app.ai_service._provider_configs", return_value=[provider("primary"), provider("backup1")]),
            patch("app.ai_service._get_client", side_effect=[primary_client, backup_client]),
        ):
            answer = await generate_reply("Hello")

        self.assertEqual(answer, "Backup response")
        primary_create.assert_awaited_once()
        backup_create.assert_awaited_once()

    async def test_returns_safe_message_when_all_providers_fail(self):
        failed_create = AsyncMock(side_effect=RuntimeError("private provider detail"))
        failed_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=failed_create))
        )

        with (
            patch("app.ai_service._provider_configs", return_value=[provider("primary")]),
            patch("app.ai_service._get_client", return_value=failed_client),
        ):
            answer = await generate_reply("Hello")

        self.assertIn("AI ҷавоб дода натавонист", answer)
        self.assertNotIn("private provider detail", answer)

    async def test_reports_missing_provider_configuration(self):
        with patch("app.ai_service._provider_configs", return_value=[]):
            answer = await generate_reply("Hello")

        self.assertIn("AI ҳоло танзим нашудааст", answer)


if __name__ == "__main__":
    unittest.main()
