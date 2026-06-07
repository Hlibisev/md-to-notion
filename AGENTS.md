# Agent Notes

All project documentation, prompts, code comments, commit messages, and public user-facing CLI strings should be written in English.

This package intentionally avoids Notion-specific unofficial SDK assumptions for file uploads. It uses raw HTTP requests so it can target the current Notion File Upload API directly.

Keep the Markdown-to-Notion renderer conservative. Data-preserving behavior is more important than stylistic cleverness. Unsupported Markdown nodes should degrade into readable paragraphs, quotes, or code blocks instead of being dropped.
